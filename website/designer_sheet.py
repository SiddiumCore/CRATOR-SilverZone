"""The website's exam sheet, using the app's own design document and geometry."""
def design():
    from src.design.model import normalize_design, element_bounds
    doc = normalize_design({"name": "Science - Class 10", "elements": [
        {"id": "header", "type": "box", "x": 12, "y": 20, "w": 186, "h": 24,
         "fill": "#F2F5F7", "color": "#D7263D", "radius": 1},
        {"id": "title", "type": "text", "x": 18, "y": 23, "w": 112, "h": 8,
         "text": "SCIENCE EXAMINATION", "fontSize": 14, "bold": True},
        {"id": "subtitle", "type": "text", "x": 18, "y": 32, "w": 112, "h": 7,
         "text": "CLASS 10  |  60 QUESTIONS", "fontSize": 8},
        {"id": "barcode1", "type": "barcode", "x": 150, "y": 26, "w": 42, "h": 12,
         "source": {"type": "static", "value": "26100001"}},
        *[{"id": f"panel{i}", "type": "box", "x": x, "y": 50, "w": 58, "h": 76,
           "color": "#D7263D", "radius": 1} for i, x in enumerate((12, 76, 140))],
        {"id": "id1", "type": "id", "x": 20.8, "y": 54, "title": "ROLL NUMBER", "name": "Roll",
         "digits": 6, "bubble": 4.5, "pitch": 6, "row": 5.5, "writeIn": True},
        {"id": "choice1", "type": "choice", "x": 99.3, "y": 54, "title": "SET", "name": "Set",
         "options": ["A", "B", "C", "D"], "role": "set", "orientation": "vertical", "row": 12},
        {"id": "qr1", "type": "qr", "x": 151.7, "y": 58, "size": 25, "quiet": 4.8,
         "source": {"type": "static", "value": "SCIENCE-CLASS10"}},
        {"id": "icr1", "type": "icr", "x": 148.5, "y": 102, "title": "EXAM CODE", "name": "Exam_Code",
         "boxes": 6, "box": 6, "gap": 1},
        {"id": "mcq1", "type": "mcq", "x": 12, "y": 132, "title": "ANSWERS", "questions": 60,
         "columns": 3, "bubble": 4.8, "pitch": 8.6, "row": 6.5, "blockGap": 16},
    ]})
    answers = next(el for el in doc['elements'] if el['id'] == 'mcq1')
    # Fill the same 186 mm grid used by the three aligned panels.
    width = element_bounds(answers, doc)[2]
    answers['blockGap'] += (186 - width) / 2
    return normalize_design(doc)

if __name__ == '__main__':
    import sys, json
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from src.design.model import lint, element_bounds
    doc = design()
    print(json.dumps({"bounds": {el['id']: element_bounds(el, doc) for el in doc['elements']}, "lint": lint(doc)}, indent=2))
