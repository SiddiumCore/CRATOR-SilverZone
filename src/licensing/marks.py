"""Demo branding outside data cells and template reading zones."""

from .runtime import demo_mark_active


def mark_workbook(workbook):
    if not demo_mark_active():
        return
    workbook.set_properties({**workbook.doc_properties, "comments": "Made with the CRATOR demo"})
    for sheet in workbook.worksheets():
        sheet.set_header('&R&"Arial,Regular"&8&K808080CRATOR demo')
        sheet.set_footer('&R&"Arial,Regular"&8&K808080CRATOR demo')


def overlap(a, b):
    width = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    height = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(0, width) * max(0, height)


def mark_corner(width, height, text_width, text_height, obstacles):
    mx, my = max(1, round(width * .01)), max(1, round(height * .01))
    right, bottom = width - mx - text_width, height - my - text_height
    boxes = [(right, bottom, text_width, text_height), (mx, bottom, text_width, text_height),
             (right, my, text_width, text_height), (mx, my, text_width, text_height)]
    # min is stable: the specified corner order also settles equal overlaps.
    return min(boxes, key=lambda box: sum(overlap(box, zone) for zone in obstacles))


def mark_image(image, obstacles):
    import cv2
    import numpy as np

    height, width = image.shape[:2]
    letter_height = max(14, round(height * .018))
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = letter_height / cv2.getTextSize("CRATOR DEMO", font, 1, 1)[0][1]
    thickness = max(1, round(letter_height / 14))
    (tw, th), baseline = cv2.getTextSize("CRATOR DEMO", font, scale, thickness)
    x, y, w, h = mark_corner(width, height, tw + 2, th + baseline + 2, obstacles)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.putText(mask, "CRATOR DEMO", (1, th + 1), font, scale, 255, thickness, cv2.LINE_AA)
    region = image[y:y + h, x:x + w]
    alpha = mask.astype(np.float32) * (.35 / 255)
    if image.ndim == 3:
        alpha = alpha[:, :, None]
    region[:] = np.rint(region * (1 - alpha) + 128 * alpha).astype(np.uint8)
    return image
