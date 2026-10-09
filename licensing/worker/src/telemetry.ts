import schemaDocument from "../../schema/telemetry.v1.json";

type Schema = Record<string, unknown>;
type Validator = (value: unknown, path: string) => string | null;

function compile(schema: Schema, root: Schema): Validator {
  if (typeof schema.$ref === "string") {
    if (!schema.$ref.startsWith("#/$defs/")) throw new Error(`Unsupported schema reference: ${schema.$ref}`);
    const defs = root.$defs as Record<string, Schema>;
    return compile(defs[schema.$ref.slice("#/$defs/".length)]!, root);
  }
  const type = schema.type;
  if (type === "object") {
    const properties = (schema.properties ?? {}) as Record<string, Schema>;
    const children = Object.entries(properties).map(([name, child]) => [name, compile(child, root)] as const);
    const required = (schema.required ?? []) as string[];
    return (value, path) => {
      if (value === null || typeof value !== "object" || Array.isArray(value)) return path;
      const record = value as Record<string, unknown>;
      for (const name of required) if (!Object.hasOwn(record, name)) return `${path}.${name}`;
      if (schema.additionalProperties === false) {
        // Unknown names can contain private data; never include them in errors.
        for (const name of Object.keys(record)) {
          if (!Object.hasOwn(properties, name)) return `${path}.additionalProperties`;
        }
      }
      for (const [name, validate] of children) {
        if (Object.hasOwn(record, name)) {
          const error = validate(record[name], `${path}.${name}`);
          if (error) return error;
        }
      }
      return null;
    };
  }
  if (type === "array") {
    const validate = compile(schema.items as Schema, root);
    return (value, path) => {
      if (!Array.isArray(value)) return path;
      if (typeof schema.maxItems === "number" && value.length > schema.maxItems) return path;
      if (typeof schema.minItems === "number" && value.length < schema.minItems) return path;
      for (let index = 0; index < value.length; index += 1) {
        const error = validate(value[index], `${path}[${index}]`);
        if (error) return error;
      }
      return null;
    };
  }
  if (type === "string") {
    const pattern = typeof schema.pattern === "string" ? new RegExp(schema.pattern, "u") : null;
    return (value, path) => {
      if (typeof value !== "string") return path;
      if (typeof schema.maxLength === "number" && value.length > schema.maxLength) return path;
      if (Array.isArray(schema.enum) && !schema.enum.includes(value)) return path;
      if (pattern && !pattern.test(value)) return path;
      return null;
    };
  }
  if (type === "integer" || type === "number") {
    return (value, path) => {
      if (typeof value !== "number" || !Number.isFinite(value) || (type === "integer" && !Number.isInteger(value))) return path;
      if (typeof schema.minimum === "number" && value < schema.minimum) return path;
      if (typeof schema.maximum === "number" && value > schema.maximum) return path;
      return null;
    };
  }
  if (type === "boolean") return (value, path) => typeof value === "boolean" ? null : path;
  throw new Error(`Unsupported telemetry schema type: ${type}`);
}

// Compile field lists and regexes once per isolate, rather than for each of 31 reports.
const validateReport = compile(schemaDocument, schemaDocument);

export function validateTelemetry(
  value: unknown, schema: Schema = schemaDocument, root: Schema = schemaDocument, path = "report"
): string | null {
  const validate = schema === schemaDocument && root === schemaDocument ? validateReport : compile(schema, root);
  return validate(value, path);
}

export const telemetrySchema = schemaDocument;
