import schemaDocument from "../../schema/telemetry.v1.json";

type Schema = Record<string, unknown>;

function resolve(schema: Schema, root: Schema): Schema {
  const reference = schema.$ref;
  if (typeof reference !== "string") return schema;
  if (!reference.startsWith("#/$defs/")) throw new Error(`Unsupported schema reference: ${reference}`);
  const defs = root.$defs as Record<string, Schema>;
  return defs[reference.slice("#/$defs/".length)]!;
}

export function validateTelemetry(value: unknown, schema: Schema = schemaDocument as Schema, root: Schema = schemaDocument as Schema, path = "report"): string | null {
  schema = resolve(schema, root);
  const type = schema.type;
  if (type === "object") {
    if (value === null || typeof value !== "object" || Array.isArray(value)) return path;
    const record = value as Record<string, unknown>;
    const properties = (schema.properties ?? {}) as Record<string, Schema>;
    const required = (schema.required ?? []) as string[];
    for (const name of required) if (!Object.hasOwn(record, name)) return `${path}.${name}`;
    if (schema.additionalProperties === false) {
      // Unknown names are attacker-controlled and may themselves contain private data.
      for (const name of Object.keys(record)) if (!Object.hasOwn(properties, name)) return `${path}.additionalProperties`;
    }
    for (const [name, child] of Object.entries(properties)) {
      if (Object.hasOwn(record, name)) {
        const error = validateTelemetry(record[name], child, root, `${path}.${name}`);
        if (error) return error;
      }
    }
    return null;
  }
  if (type === "array") {
    if (!Array.isArray(value)) return path;
    if (typeof schema.maxItems === "number" && value.length > schema.maxItems) return path;
    if (typeof schema.minItems === "number" && value.length < schema.minItems) return path;
    const itemSchema = schema.items as Schema;
    for (let index = 0; index < value.length; index += 1) {
      const error = validateTelemetry(value[index], itemSchema, root, `${path}[${index}]`);
      if (error) return error;
    }
    return null;
  }
  if (type === "string") {
    if (typeof value !== "string") return path;
    if (typeof schema.maxLength === "number" && value.length > schema.maxLength) return path;
    if (Array.isArray(schema.enum) && !schema.enum.includes(value)) return path;
    if (typeof schema.pattern === "string" && !new RegExp(schema.pattern, "u").test(value)) return path;
    return null;
  }
  if (type === "integer" || type === "number") {
    if (typeof value !== "number" || !Number.isFinite(value) || (type === "integer" && !Number.isInteger(value))) return path;
    if (typeof schema.minimum === "number" && value < schema.minimum) return path;
    if (typeof schema.maximum === "number" && value > schema.maximum) return path;
    return null;
  }
  if (type === "boolean") return typeof value === "boolean" ? null : path;
  throw new Error(`Unsupported telemetry schema type at ${path}`);
}

export const telemetrySchema = schemaDocument;
