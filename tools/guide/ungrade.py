"""Put the class test batches back to "not graded" (Section B keeps its saved key and settings)."""
from paths import DEMO

RES = DEMO / "results"
for name, drop_config in (("Class Test - Section B", False), ("Class Test - Section A", True)):
	folder = RES / name
	targets = [folder / ".crator" / "evaluation_result.json", folder / ".crator" / "evaluation_summary.json"]
	targets += list(folder.glob("*_Results.*")) + list(folder.glob("*_Analysis.pdf"))
	if drop_config:
		targets.append(folder / ".crator" / "evaluation.json")
	for path in targets:
		if path.is_file():
			path.unlink()
			print("removed", path.relative_to(RES))
	print(name, "->", sorted(p.name for p in folder.iterdir()), sorted(p.name for p in (folder / ".crator").iterdir()))
