/** Library IDs may disappear after an update or deletion of a user template. */
export const DEFAULT_TEMPLATE_ID = "olympiad-50";

export function availableTemplateId(selected: string, templates: ReadonlyArray<{ id: string }>): string {
	if (templates.some((item) => item.id === selected)) return selected;
	return templates.find((item) => item.id === DEFAULT_TEMPLATE_ID)?.id ?? templates[0]?.id ?? selected;
}
