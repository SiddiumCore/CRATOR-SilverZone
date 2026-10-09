// Paste into a script bound to the owner's Sheet. Enable the Google Sheets service.
var CRATOR_TABLES = ["keys", "pcs", "seats", "usage", "demo_requests"];
var CRATOR_DATE_FIELDS = [
  "updates_until",
  "valid_until",
  "moves_reset_at",
  "demo_started_at",
  "created_at",
  "updated_at",
  "first_seen",
  "last_seen",
  "activated_at",
  "deactivated_at",
  "received_at",
  "expires_at",
  "sealed_at"
];
function onOpen() {
  SpreadsheetApp.getUi().createMenu("CRATOR").addItem("Sync now", "syncCrator").addItem("Set up daily sync",
    "installDailyTrigger").addToUi();
}
function installDailyTrigger() {
  ScriptApp.getProjectTriggers().forEach(function(trigger) {
    if (trigger.getHandlerFunction() === "syncCrator") ScriptApp.deleteTrigger(trigger);
  });
  ScriptApp.newTrigger("syncCrator").timeBased().everyDays(1).atHour(6).create();
  SpreadsheetApp.getUi().alert("Daily sync is set for around 6 am in the script time zone.");
}
function safeSheetText(value) {
  // Match the Worker CSV protection, without double-prefixing already escaped text.
  return /^[\s\u0000-\u001f]*[=+@-]/.test(value) ? "'" + value : value;
}
function syncError(sentence) {
  var error = new Error(sentence);
  error.cratorSafe = true;
  return error;
}
function sheetCell(value, column) {
  if (value === null || value === undefined) return "";
  if (CRATOR_DATE_FIELDS.indexOf(column) >= 0) {
    if (!Number.isInteger(value) || value < 0
      || value > 9999999999) throw syncError("Export contains an invalid date. Previous tabs were kept.");
    return new Date(value * 1e3).toISOString();
  }
  if (typeof value === "number") {
    if (!Number.isFinite(value)) throw syncError("Export contains an invalid number. Previous tabs were kept.");
    return value;
  }
  if (typeof value === "boolean") return value;
  return safeSheetText(typeof value === "object" ? JSON.stringify(value) : String(value));
}
function rowsToSheet(rows, syncedAt) {
  if (!Array.isArray(rows) || rows.some(function(row) {
    return !row || typeof row !== "object" || Array.isArray(row);
  })) throw syncError("Export has an unexpected format. Previous tabs were kept.");
  var columns = [];
  rows.forEach(function(row) {
    Object.keys(row).forEach(function(key) {
      if (columns.indexOf(key) < 0) columns.push(key);
    });
  });
  if (!columns.length) columns = ["No records"];
  var width = Math.max(2, columns.length);
  var pad = function(row) {
    while (row.length < width) row.push("");
    return row;
  };
  return [pad(["Last synced (UTC)", syncedAt]), pad(columns.map(safeSheetText))].concat(rows.map(function(row) {
    return pad(columns.map(function(column) {
      return sheetCell(row[column], column);
    }));
  }));
}
function asEnteredValue(value) {
  // stringValue never creates a formula, including text from nested JSON and headers.
  return typeof value === "number" ? { numberValue: value } : typeof value === "boolean" ? { boolValue: value }
    : { stringValue: String(value) };
}
function rewriteRequests(sheetId, values, oldRows, oldColumns) {
  var rows = Math.max(oldRows, values.length), columns = Math.max(oldColumns, values[0].length);
  return [
    { updateSheetProperties: { properties: { sheetId, gridProperties: { rowCount: rows, columnCount: columns } },
      fields: "gridProperties.rowCount,gridProperties.columnCount" } },
    { updateCells: {
      range: { sheetId, startRowIndex: 0, endRowIndex: rows, startColumnIndex: 0, endColumnIndex: columns },
      rows: values.map(function(row) {
        return { values: row.map(function(value) {
          return { userEnteredValue: asEnteredValue(value) };
        }) };
      }),
      fields: "userEnteredValue"
    } }
  ];
}
function syncLog(book, sentence) {
  var log = book.getSheetByName("Sync log") || book.insertSheet("Sync log");
  if (!log.getLastRow()) log.appendRow(["When (UTC)", "Result"]);
  log.appendRow([(new Date()).toISOString(), safeSheetText(sentence)]);
  // Bound log growth without changing the mirrored tabs.
  if (log.getLastRow() > 501) log.deleteRows(2, log.getLastRow() - 501);
}
function syncCrator() {
  var book = SpreadsheetApp.getActiveSpreadsheet();
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(1e3)) {
    syncLog(book, "Another sync is already running. Try again later.");
    return;
  }
  try {
    var props = PropertiesService.getScriptProperties();
    var host = (props.getProperty("ADMIN_HOST") || "").trim();
    var clientId = props.getProperty("CF-Access-Client-Id");
    var clientSecret = props.getProperty("CF-Access-Client-Secret");
    if (!/^(?:[a-z0-9-]+\.)+[a-z]{2,}$/i.test(host) || !clientId
      || !clientSecret) throw syncError("Set ADMIN_HOST and both Cloudflare Access token properties in Project Settings. " +
        "Previous tabs were kept.");
    var deadline = Date.now() + 24e4;
    var exports = CRATOR_TABLES.map(function(table) {
      return { table, offset: 0, rows: [], bytes: 0 };
    });
    var pending = exports.slice();
    while (pending.length) {
      if (Date.now() > deadline) throw syncError("Sync took too long. Previous tabs were kept. Try again later.");
      var requests = pending.map(function(item) {
        return {
          url: "https://" + host + "/admin/api/export?table=" + item.table + "&format=json&limit=500&offset=" + item.offset,
          method: "get",
          headers: { "CF-Access-Client-Id": clientId, "CF-Access-Client-Secret": clientSecret },
          muteHttpExceptions: true,
          followRedirects: false,
          validateHttpsCertificates: true
        };
      });
      var responses;
      try {
        responses = UrlFetchApp.fetchAll(requests);
      } catch (_) {
        throw syncError("Could not reach CRATOR before the network timeout. Previous tabs were kept. Try again later.");
      }
      if (Date.now() > deadline) throw syncError("Sync took too long. Previous tabs were kept. Try again later.");
      if (responses.length !== pending.length) throw syncError("Not all exports arrived. Previous tabs were kept.");
      var nextPages = [];
      responses.forEach(function(response, index) {
        var item = pending[index];
        var status = response.getResponseCode();
        if (status !== 200) {
          throw syncError("Could not read " + item.table + " (response " + status + "). " +
            "Check the Access token, its policy and EXPORT_CLIENT_IDS. Previous tabs were kept.");
        }
        var body = response.getContentText();
        item.bytes += body.length;
        if (item.bytes > 2e7) throw syncError("Export is too large for this Sheet sync. Previous tabs were kept.");
        var data;
        try {
          data = JSON.parse(body);
        } catch (_) {
          throw syncError("Export was not valid JSON. Check the Access policy. Previous tabs were kept.");
        }
        if (!data || data.table !== item.table) throw syncError("Export has an unexpected table. Previous tabs were kept.");
        if (!Array.isArray(data.rows) || data.rows.length > 1e3) {
          throw syncError("Export has an unexpected format. Previous tabs were kept.");
        }
        if (data.next !== null) {
          if (!Number.isInteger(data.next) || data.next !== item.offset + data.rows.length || !data.rows.length) {
            throw syncError("Export has an invalid next page. Previous tabs were kept.");
          }
          item.offset = data.next;
          nextPages.push(item);
        }
        Array.prototype.push.apply(item.rows, data.rows);
      });
      pending = nextPages;
    }
    var syncedAt = (new Date()).toISOString();
    var tables = exports.map(function(item) {
      return rowsToSheet(item.rows, syncedAt);
    });
    if (tables.reduce(function(sum, values) {
      return sum + values.length * values[0].length;
    }, 0) > 1e6) throw syncError("Export is too large for one safe sync. Previous tabs were kept.");
    var nextId = book.getSheets().reduce(function(max, sheet) {
      return Math.max(max, sheet.getSheetId());
    }, 0) + 1;
    var changes = [];
    CRATOR_TABLES.forEach(function(table, index) {
      var sheet = book.getSheetByName(table), id = sheet ? sheet.getSheetId() : nextId++;
      if (!sheet) changes.push({ addSheet: { properties: { sheetId: id, title: table } } });
      changes = changes.concat(rewriteRequests(id, tables[index], sheet ? sheet.getMaxRows() : 1e3, sheet ? sheet.getMaxColumns() : 26));
    });
    if (Date.now() > deadline) throw syncError("Sync took too long. Previous tabs were kept. Try again later.");
    try {
      // Google Sheets applies this whole batch atomically. A rejected write changes no table.
      Sheets.Spreadsheets.batchUpdate({ requests: changes }, book.getId());
    } catch (_) {
      throw syncError("Google Sheets could not save the sync. Check that the Google Sheets service is " +
        "enabled. No partial table write was made.");
    }
    syncLog(book, "All five CRATOR tables synced successfully.");
  } catch (error) {
    // Only our own sentences reach the log; provider exception text could contain secrets.
    var message = error && error.cratorSafe === true ? error.message
      : "Sync could not finish. Previous tabs were kept. Check the script setup and try again.";
    syncLog(book, message);
  } finally {
    lock.releaseLock();
  }
}
