package org.crator.access;

import com.healthmarketscience.jackcess.Column;
import com.healthmarketscience.jackcess.ColumnBuilder;
import com.healthmarketscience.jackcess.DataType;
import com.healthmarketscience.jackcess.Database;
import com.healthmarketscience.jackcess.DatabaseBuilder;
import com.healthmarketscience.jackcess.PropertyMap;
import com.healthmarketscience.jackcess.Row;
import com.healthmarketscience.jackcess.Table;
import com.healthmarketscience.jackcess.TableBuilder;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.PushbackReader;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Creates and round-trip verifies CRATOR Access databases without native code. */
public final class AccessCsvExporter {
    private static final String MAPPING_HEADER = "CRATOR_ACCESS_MAPPING_V1";
    private static final String JACKCESS_VERSION = "4.0.11";
    private static final int BATCH_SIZE = 1000;

    private AccessCsvExporter() {
    }

    public static void main(String[] args) {
        try {
            if (args.length == 1 && "version".equals(args[0])) {
                System.out.println("CRATOR_ACCESS_HELPER_OK jackcess=" + JACKCESS_VERSION);
                return;
            }

            Arguments arguments = Arguments.parse(args);
            List<MappingColumn> mapping = readMapping(arguments.mapping);
            long rows;
            if ("export".equals(arguments.mode)) {
                rows = export(arguments.csv, arguments.database, arguments.table, mapping);
                System.out.println("CRATOR_ACCESS_EXPORT_OK rows=" + rows);
            } else if ("verify".equals(arguments.mode)) {
                rows = verify(arguments.csv, arguments.database, arguments.table, mapping);
                System.out.println("CRATOR_ACCESS_VERIFY_OK rows=" + rows);
            } else {
                throw new IllegalArgumentException("Mode must be 'export' or 'verify'");
            }
        } catch (Exception exception) {
            String message = exception.getMessage();
            System.err.println("CRATOR Access helper failed: "
                    + ((message == null || message.isBlank())
                    ? exception.getClass().getSimpleName() : message));
            if ("1".equals(System.getenv("CRATOR_ACCESS_DEBUG"))) {
                exception.printStackTrace(System.err);
            }
            System.exit(2);
        }
    }

    private static long export(
            Path csvPath,
            Path databasePath,
            String tableName,
            List<MappingColumn> mapping) throws IOException {
        if (!Files.isRegularFile(csvPath)) {
            throw new IOException("CSV input does not exist");
        }
        if (Files.exists(databasePath)) {
            throw new IOException("Access output already exists");
        }
        Path parent = databasePath.getParent();
        if (parent == null || !Files.isDirectory(parent)) {
            throw new IOException("Access output directory does not exist");
        }

        try (CsvRecordReader csv = CsvRecordReader.open(csvPath)) {
            CsvRecord header = requireHeader(csv, mapping);
            DatabaseBuilder builder = new DatabaseBuilder(databasePath.toFile())
                    // Jet 4 .mdb (Access 2000 format): the SilverZone ERP reads .mdb, not .accdb (23 Nov 2026).
                    .setFileFormat(Database.FileFormat.V2000)
                    .setAutoSync(false);
            try (Database database = builder.create()) {
                TableBuilder tableBuilder = new TableBuilder(tableName);
                for (MappingColumn column : mapping) {
                    tableBuilder.addColumn(new ColumnBuilder(column.destination, DataType.MEMO)
                            .putProperty(PropertyMap.ALLOW_ZERO_LEN_PROP, true));
                }
                Table table = tableBuilder.toTable(database);

                long rows = 0;
                List<Object[]> batch = new ArrayList<>(BATCH_SIZE);
                CsvRecord record;
                while ((record = csv.next()) != null) {
                    if (record.blankLine) {
                        continue;
                    }
                    validateWidth(record, header.values.size(), rows + 2);
                    batch.add(record.values.toArray(new Object[0]));
                    rows++;
                    if (batch.size() == BATCH_SIZE) {
                        table.addRows(batch);
                        batch.clear();
                    }
                }
                if (!batch.isEmpty()) {
                    table.addRows(batch);
                }
                database.flush();
                return rows;
            }
        }
    }

    private static long verify(
            Path csvPath,
            Path databasePath,
            String tableName,
            List<MappingColumn> mapping) throws IOException {
        if (!Files.isRegularFile(databasePath)) {
            throw new IOException("Access database does not exist");
        }

        try (CsvRecordReader csv = CsvRecordReader.open(csvPath);
             Database database = DatabaseBuilder.open(databasePath.toFile())) {
            CsvRecord header = requireHeader(csv, mapping);
            Table table = database.getTable(tableName);
            if (table == null) {
                throw new IOException("Expected Access table is missing");
            }
            List<? extends Column> columns = table.getColumns();
            if (columns.size() != mapping.size()) {
                throw new IOException("Access column count does not match CSV mapping");
            }
            for (int index = 0; index < mapping.size(); index++) {
                Column actual = columns.get(index);
                MappingColumn expected = mapping.get(index);
                if (!expected.destination.equals(actual.getName())) {
                    throw new IOException("Access field name mismatch at column " + (index + 1));
                }
                if (actual.getType() != DataType.MEMO) {
                    throw new IOException("Access field is not Long Text at column " + (index + 1));
                }
            }

            Iterator<Row> actualRows = table.iterator();
            long rowNumber = 0;
            CsvRecord expectedRecord;
            while ((expectedRecord = csv.next()) != null) {
                if (expectedRecord.blankLine) {
                    continue;
                }
                rowNumber++;
                validateWidth(expectedRecord, header.values.size(), rowNumber + 1);
                if (!actualRows.hasNext()) {
                    throw new IOException("Access database has fewer rows than the CSV");
                }
                Row actualRow = actualRows.next();
                for (int index = 0; index < mapping.size(); index++) {
                    Object actualValue = actualRow.get(mapping.get(index).destination);
                    String expectedValue = expectedRecord.values.get(index);
                    if (!(actualValue instanceof String)
                            || !expectedValue.equals((String) actualValue)) {
                        throw new IOException("Text value mismatch at row " + rowNumber
                                + ", column " + (index + 1));
                    }
                }
            }
            if (actualRows.hasNext()) {
                throw new IOException("Access database has more rows than the CSV");
            }
            return rowNumber;
        }
    }

    private static CsvRecord requireHeader(
            CsvRecordReader csv, List<MappingColumn> mapping) throws IOException {
        CsvRecord header = csv.next();
        if (header == null || header.blankLine) {
            throw new IOException("CSV is empty or has no header row");
        }
        validateWidth(header, mapping.size(), 1);
        for (int index = 0; index < mapping.size(); index++) {
            String actual = header.values.get(index).strip();
            if (!mapping.get(index).source.equals(actual)) {
                throw new IOException("CSV header mismatch at column " + (index + 1));
            }
        }
        return header;
    }

    private static void validateWidth(CsvRecord record, int width, long rowNumber)
            throws IOException {
        if (record.values.size() != width) {
            throw new IOException("CSV row " + rowNumber + " has " + record.values.size()
                    + " columns; expected " + width);
        }
    }

    private static List<MappingColumn> readMapping(Path mappingPath) throws IOException {
        List<String> lines = Files.readAllLines(mappingPath, StandardCharsets.US_ASCII);
        if (lines.isEmpty() || !MAPPING_HEADER.equals(lines.get(0))) {
            throw new IOException("Unsupported or corrupt field mapping file");
        }
        Base64.Decoder decoder = Base64.getDecoder();
        List<MappingColumn> mapping = new ArrayList<>();
        for (int index = 1; index < lines.size(); index++) {
            String line = lines.get(index);
            if (line.isEmpty()) {
                continue;
            }
            String[] encoded = line.split("\\t", -1);
            if (encoded.length != 2) {
                throw new IOException("Invalid field mapping at line " + (index + 1));
            }
            try {
                String source = new String(decoder.decode(encoded[0]), StandardCharsets.UTF_8);
                String destination = new String(decoder.decode(encoded[1]), StandardCharsets.UTF_8);
                mapping.add(new MappingColumn(source, destination));
            } catch (IllegalArgumentException exception) {
                throw new IOException("Invalid field mapping encoding at line " + (index + 1),
                        exception);
            }
        }
        if (mapping.isEmpty()) {
            throw new IOException("Field mapping is empty");
        }
        return mapping;
    }

    private static final class MappingColumn {
        private final String source;
        private final String destination;

        private MappingColumn(String source, String destination) {
            this.source = source;
            this.destination = destination;
        }
    }

    private static final class Arguments {
        private final String mode;
        private final Path csv;
        private final Path database;
        private final String table;
        private final Path mapping;

        private Arguments(String mode, Path csv, Path database, String table, Path mapping) {
            this.mode = mode;
            this.csv = csv;
            this.database = database;
            this.table = table;
            this.mapping = mapping;
        }

        private static Arguments parse(String[] args) {
            if (args.length < 1) {
                throw new IllegalArgumentException("Missing export or verify mode");
            }
            Map<String, String> values = new LinkedHashMap<>();
            for (int index = 1; index < args.length; index += 2) {
                if (index + 1 >= args.length || !args[index].startsWith("--")) {
                    throw new IllegalArgumentException("Arguments must be --name value pairs");
                }
                String prior = values.put(args[index], args[index + 1]);
                if (prior != null) {
                    throw new IllegalArgumentException("Duplicate argument " + args[index]);
                }
            }
            requireOnly(values, "--csv", "--database", "--table", "--mapping");
            return new Arguments(
                    args[0],
                    Paths.get(required(values, "--csv")).toAbsolutePath().normalize(),
                    Paths.get(required(values, "--database")).toAbsolutePath().normalize(),
                    required(values, "--table"),
                    Paths.get(required(values, "--mapping")).toAbsolutePath().normalize());
        }

        private static String required(Map<String, String> values, String name) {
            String value = values.get(name);
            if (value == null || value.isBlank()) {
                throw new IllegalArgumentException("Missing required argument " + name);
            }
            return value;
        }

        private static void requireOnly(Map<String, String> values, String... allowed) {
            for (String key : values.keySet()) {
                boolean found = false;
                for (String expected : allowed) {
                    if (expected.equals(key)) {
                        found = true;
                        break;
                    }
                }
                if (!found) {
                    throw new IllegalArgumentException("Unknown argument " + key);
                }
            }
        }
    }

    /** Minimal strict RFC-4180-style parser with UTF-8 BOM and multiline support. */
    private static final class CsvRecordReader implements AutoCloseable {
        private final PushbackReader reader;
        private boolean firstCharacter = true;

        private CsvRecordReader(Reader reader) {
            this.reader = new PushbackReader(new BufferedReader(reader), 1);
        }

        private static CsvRecordReader open(Path path) throws IOException {
            return new CsvRecordReader(Files.newBufferedReader(path, StandardCharsets.UTF_8));
        }

        private CsvRecord next() throws IOException {
            List<String> values = new ArrayList<>();
            StringBuilder field = new StringBuilder();
            boolean inQuotes = false;
            boolean closedQuote = false;
            boolean sawCharacter = false;
            boolean recordHadContent = false;

            while (true) {
                int read = reader.read();
                if (firstCharacter) {
                    firstCharacter = false;
                    if (read == 0xFEFF) {
                        read = reader.read();
                    }
                }

                if (read == -1) {
                    if (inQuotes) {
                        throw new IOException("CSV ended inside a quoted field");
                    }
                    if (!sawCharacter && values.isEmpty() && field.length() == 0) {
                        return null;
                    }
                    values.add(field.toString());
                    return new CsvRecord(values, false);
                }

                char character = (char) read;
                sawCharacter = true;
                if (inQuotes) {
                    recordHadContent = true;
                    if (character == '"') {
                        int following = reader.read();
                        if (following == '"') {
                            field.append('"');
                        } else {
                            inQuotes = false;
                            closedQuote = true;
                            if (following != -1) {
                                reader.unread(following);
                            }
                        }
                    } else {
                        field.append(character);
                    }
                    continue;
                }

                if (closedQuote && character != ',' && character != '\r' && character != '\n') {
                    throw new IOException("Unexpected character after a closing CSV quote");
                }
                if (character == ',' ) {
                    recordHadContent = true;
                    values.add(field.toString());
                    field.setLength(0);
                    closedQuote = false;
                } else if (character == '\n') {
                    values.add(field.toString());
                    return new CsvRecord(values, !recordHadContent);
                } else if (character == '\r') {
                    int following = reader.read();
                    if (following != '\n' && following != -1) {
                        reader.unread(following);
                    }
                    values.add(field.toString());
                    return new CsvRecord(values, !recordHadContent);
                } else if (character == '"' && field.length() == 0 && !closedQuote) {
                    recordHadContent = true;
                    inQuotes = true;
                } else {
                    recordHadContent = true;
                    field.append(character);
                }
            }
        }

        @Override
        public void close() throws IOException {
            reader.close();
        }
    }

    private static final class CsvRecord {
        private final List<String> values;
        private final boolean blankLine;

        private CsvRecord(List<String> values, boolean blankLine) {
            this.values = values;
            this.blankLine = blankLine;
        }
    }
}
