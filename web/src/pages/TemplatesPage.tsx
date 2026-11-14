import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
	Copy,
	DotsThree,
	DownloadSimple,
	FileArrowUp,
	Flask,
	FolderOpen,
	MagnifyingGlass,
	MagnifyingGlassPlus,
	PencilSimple,
	PenNib,
	Play,
	Plus,
	Printer,
	Scan,
	SquaresFour,
	Trash,
} from "@phosphor-icons/react";
import { ApiError, errorMessage } from "../api/http";
import { deleteTemplate, duplicateTemplate, exportTemplateUrl, importTemplate, listTemplates, openUserTemplatesFolder, type TemplateSummary } from "../api/platform";
import { TemplateCard, TemplateLightbox } from "../components/TemplateGallery";
import { ImportReplaceDialog, type ImportChoice } from "../components/ImportReplaceDialog";
import { TestDialog } from "../components/TestDialog";
import { GuideLink } from "../guide/GuideLink";
import { navigate, type Route } from "../lib/router";
import { useApp } from "../lib/store";
import { Button, EmptyState, IconButton, Menu, Segmented, useConfirm } from "../ui";
import { DrawerEditor } from "../editor/DrawerEditor";
import { DesignerEditor } from "../designer/DesignerEditor";
import { PrintPage } from "../designer/PrintPage";

export function TemplatesPage({ route }: { route: Route }) {
	const [, action, id] = route.path;
	if (action === "edit" && id) return <DrawerEditor key={id} templateId={id} />;
	if (action === "draw") return <DrawerEditor key="new-draw" templateId={null} />;
	if (action === "design") return <DesignerEditor key={id ?? "new"} templateId={id ?? null} preset={route.query.get("preset")} />;
	if (action === "print" && id) return <PrintPage key={id} templateId={id} />;
	return <TemplateLibrary />;
}

function TemplateLibrary() {
	const { toast, prefs, setPrefs, licence } = useApp();
	const demo = Boolean(licence?.enforced && licence.type === "demo");
	const confirm = useConfirm();
	const [templates, setTemplates] = useState<TemplateSummary[] | null>(null);
	const [query, setQuery] = useState("");
	const [scope, setScope] = useState<"all" | "mine" | "builtin">("all");
	const [testing, setTesting] = useState<string | null>(null);
	const [zoomIndex, setZoomIndex] = useState<number | null>(null);
	const importRef = useRef<HTMLInputElement>(null);
	const [replaceAsk, setReplaceAsk] = useState<{ name: string; fileName: string; resolve: (choice: ImportChoice) => void } | null>(null);

	const load = useCallback(() => {
		listTemplates()
			.then((response) => setTemplates(response.templates))
			.catch((error) => {
				setTemplates([]);
				toast("error", "Templates could not be loaded", errorMessage(error));
			});
	}, [toast]);
	useEffect(load, [load]);

	const visible = useMemo(() => {
		const needle = query.trim().toLowerCase();
		return (templates ?? []).filter((item) => {
			if (scope === "mine" && item.builtin) return false;
			if (scope === "builtin" && !item.builtin) return false;
			return !needle || `${item.name} ${item.description}`.toLowerCase().includes(needle);
		});
	}, [templates, query, scope]);

	/** Card click, "Use for processing" in its menu, and "Use this template" in the preview. */
	const selectForProcessing = (template: TemplateSummary) => {
		if (template.problem) {
			toast("error", `“${template.name}” cannot be used`, template.problem);
			return;
		}
		setZoomIndex(null);
		setPrefs({ templateId: template.id });
		toast("success", "Template selected for processing", template.name);
		navigate("process");
	};

	const onImport = async (file: File | undefined) => {
		if (!file) return;
		try {
			let response: Awaited<ReturnType<typeof importTemplate>>;
			try {
				response = await importTemplate(file, "ask");
			} catch (error) {
				// Its name is taken: Replace (the same template, a backup kept) or Keep both (owner, 14 November 2026).
				if (!(error instanceof ApiError && error.code === "template_exists")) throw error;
				const existing = error.details.existing as { id: string; name: string };
				const choice = await new Promise<ImportChoice>((resolve) => setReplaceAsk({ name: existing.name, fileName: file.name, resolve }));
				setReplaceAsk(null);
				if (choice === "cancel") return;
				response = await importTemplate(file, choice, existing.id);
			}
			if (response.template.replaced) toast("success", "Template replaced", `“${response.template.name}” is the imported one now; the previous version is in the template-backups folder.`);
			else toast("success", "Template imported", response.template.name);
			load();
		} catch (error) {
			toast("error", "Import failed", errorMessage(error));
		} finally {
			if (importRef.current) importRef.current.value = "";
		}
	};

	const duplicate = async (template: TemplateSummary) => {
		try {
			const response = await duplicateTemplate(template.id);
			toast("success", "Copy created", response.template.name);
			load();
			return response.template;
		} catch (error) {
			toast("error", "Could not duplicate", errorMessage(error));
			return null;
		}
	};

	const remove = async (template: TemplateSummary) => {
		const ok = await confirm({ title: `Delete “${template.name}”?`, body: "The template and its images are removed from this computer. Results already produced with it are not affected.", confirmLabel: "Delete template", danger: true });
		if (!ok) return;
		try {
			await deleteTemplate(template.id);
			toast("success", "Template deleted");
			load();
		} catch (error) {
			toast("error", "Could not delete", errorMessage(error));
		}
	};

	const edit = async (template: TemplateSummary) => {
		if (template.builtin) {
			const ok = await confirm({ title: "Built-in templates are read-only", body: "CRATOR will make an editable copy for you.", confirmLabel: "Make a copy and edit" });
			if (!ok) return;
			const copy = await duplicate(template);
			if (copy) navigate(copy.hasDesign ? `templates/design/${copy.id}` : `templates/edit/${copy.id}`);
			return;
		}
		navigate(template.hasDesign ? `templates/design/${template.id}` : `templates/edit/${template.id}`);
	};

	return (
		<div className="page">
			<div className="page-inner">
				<div className="page-head">
					<div>
						<div className="page-title">
							<h1>Templates</h1>
							<GuideLink id="templates" title="Templates" size="md" />
						</div>
						<p className="lede">A template maps every bubble, barcode, QR code and handwriting box on a sheet. Draw one on a scan of an existing sheet, or design a new printable sheet from scratch.</p>
					</div>
					<div className="row">
						<input ref={importRef} type="file" accept=".zip,.json,.locked" hidden onChange={(event) => onImport(event.target.files?.[0])} />
						<Button icon={<FileArrowUp size={15} />} onClick={() => importRef.current?.click()}>
							Import
						</Button>
						<Menu
							trigger={(props) => (
								<Button variant="primary" icon={<Plus size={15} weight="bold" />} {...props}>
									New template
								</Button>
							)}
						>
							{(close) => (
								<>
									<button type="button" onClick={() => (close(), navigate("templates/draw"))} data-tip="Draw on a scanned template" data-tip-desc="Open a scan of a sheet you already use and mark its bubbles, codes and boxes." data-tip-side="left">
										<Scan size={16} /> Draw on a scanned template
									</button>
									<button type="button" onClick={() => (close(), navigate("templates/design"))} data-tip="Design a new template" data-tip-desc="Lay out a new answer sheet to print, from a blank page or a starter." data-tip-side="left">
										<PenNib size={16} /> Design a new template
									</button>
								</>
							)}
						</Menu>
					</div>
				</div>

				<div className="row between wrap">
					<Segmented
						value={scope}
						onChange={setScope}
						ariaLabel="Template scope"
						options={[
							{ value: "all", label: "All" },
							{ value: "mine", label: "My templates" },
							{ value: "builtin", label: "Built-in" },
						]}
					/>
					<div className="row">
						<div className="search-box" style={{ width: 260 }}>
							<MagnifyingGlass size={15} />
							<input className="input sm" placeholder="Search templates" value={query} onChange={(event) => setQuery(event.target.value)} />
						</div>
						<IconButton label="Open my templates folder" onClick={() => openUserTemplatesFolder().catch((error) => toast("error", "Could not open folder", errorMessage(error)))}>
							<FolderOpen size={16} />
						</IconButton>
					</div>
				</div>

				{templates === null ? (
					<div className="tpl-grid">
						{[0, 1, 2, 3].map((index) => (
							<div key={index} className="skeleton" style={{ height: 320 }} />
						))}
					</div>
				) : visible.length ? (
					<div className="tpl-grid">
						{visible.map((template, index) => (
							<TemplateCard
								key={template.id}
								template={template}
								selected={template.id === prefs.templateId}
								onClick={() => selectForProcessing(template)}
								onZoom={() => setZoomIndex(index)}
								clickHint="Use for processing"
								actions={
									<Menu
										trigger={(props) => (
											<IconButton label="Template actions" size="sm" {...props}>
												<DotsThree size={18} weight="bold" />
											</IconButton>
										)}
									>
										{(close) => (
											<>
												<button
													type="button"
													onClick={() => {
														close();
														selectForProcessing(template);
													}}
													disabled={Boolean(template.problem)}
												>
													<Play size={15} /> Use for processing
												</button>
												<button type="button" onClick={() => (close(), setZoomIndex(index))}>
													<MagnifyingGlassPlus size={15} /> Preview larger
												</button>
												<button type="button" onClick={() => (close(), setTesting(template.id))} disabled={Boolean(template.problem)}>
													<Flask size={15} /> Test on sample sheets
												</button>
												<button type="button" onClick={() => (close(), void edit(template))}>
													<PencilSimple size={15} /> {template.builtin ? "Copy and edit" : "Edit"}
												</button>
												<button type="button" onClick={() => (close(), navigate(`templates/print/${template.id}`))} disabled={!template.hasDesign}>
													<Printer size={15} /> Print sheets
												</button>
												<hr />
												<button type="button" onClick={() => (close(), void duplicate(template))}>
													<Copy size={15} /> Duplicate
												</button>
												<button
													type="button"
													disabled={demo || template.locked}
													title={demo ? "Exporting templates needs a full licence." : template.locked ? "Protected: opens only on this PC" : undefined}
													onClick={() => (close(), window.open(exportTemplateUrl(template.id), "_blank"))}
												>
													<DownloadSimple size={15} /> Export file
												</button>
												{demo && <span className="small muted">Exporting templates needs a full licence.</span>}
												{!template.builtin && (
													<>
														<hr />
														<button type="button" className="danger" onClick={() => (close(), void remove(template))}>
															<Trash size={15} /> Delete
														</button>
													</>
												)}
											</>
										)}
									</Menu>
								}
							/>
						))}
					</div>
				) : (
					<EmptyState
						icon={<SquaresFour size={22} />}
						title={templates.length ? "No templates match" : "No templates yet"}
						actions={
							<>
								<Button icon={<Scan size={15} />} onClick={() => navigate("templates/draw")}>
									Draw on a scanned template
								</Button>
								<Button variant="primary" icon={<PenNib size={15} />} onClick={() => navigate("templates/design")}>
									Design a new template
								</Button>
							</>
						}
					>
						{templates.length ? "Try another search or scope." : "Start from a scan of a sheet you already use, or design one to print."}
					</EmptyState>
				)}
			</div>
			<ImportReplaceDialog name={replaceAsk?.name ?? null} fileName={replaceAsk?.fileName ?? ""} onChoose={(choice) => replaceAsk?.resolve(choice)} />
			{testing && <TestDialog open onClose={() => setTesting(null)} templateId={testing} aiBoxes={templates?.find((item) => item.id === testing)?.handwritingEngines?.gemini} onTemplateChanged={() => load()} />}
			{zoomIndex !== null && visible.length > 0 && (
				<TemplateLightbox templates={visible} index={Math.min(zoomIndex, visible.length - 1)} onIndexChange={setZoomIndex} onClose={() => setZoomIndex(null)} selectedId={prefs.templateId} onUse={selectForProcessing} />
			)}
		</div>
	);
}
