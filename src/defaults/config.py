from dotmap import DotMap

CONFIG_DEFAULTS = DotMap(
    {
        "dimensions": {
            "display_height": 2480,
            "display_width": 1640,
            "processing_height": 820,
            "processing_width": 666,
        },
        "threshold_params": {
            "GAMMA_LOW": 0.7,
            "MIN_GAP": 15,
            "MIN_JUMP": 15,
            "CONFIDENT_SURPLUS": 3,
            "JUMP_DELTA": 20,
            "PAGE_TYPE_FOR_THRESHOLD": "white",
        },
        # Centre-ink fallback (src/core.py), used only when the average
        # darkness finds no mark in a question: thin slashes, crosses, loops.
        "stroke_params": {
            "DARK_PIXEL_THRESHOLD": 180,
            "MIN_INK_RATIO": 0.04,
            "MIN_CONTRAST": 0.03,
            "INNER_MARGIN_RATIO": 0.22,
        },
        # The template's "Light marks" setting (src/generic/runner.py sets it
        # from LIGHT_MARK_LEVEL_PARAMS). Off for Standard: nothing below is
        # used. On: a second look at questions the reading above leaves blank,
        # counting centre ink at least INK_DROP darker than the question's paper.
        "light_marks": {
            "enabled": False,
            "INK_DROP": 45,
            "MIN_INK_RATIO": 0.03,
            "MIN_CONTRAST": 0.03,
            "INNER_MARGIN_RATIO": 0.2,
        },
        "alignment_params": {
            # Note: 'auto_align' enables automatic template alignment, use if the scans show slight misalignments.
            "auto_align": False,
            "match_col": 5,
            "max_steps": 20,
            "stride": 1,
            "thickness": 3,
        },
        "outputs": {
            "show_image_level": 0,
            "save_image_level": 0,
            "save_detections": True,
            "filter_out_multimarked_files": False,
        },
    },
    _dynamic=False,
)

# ``light_marks`` limits for each level of the template's "Light marks"
# setting (src/generic/fields.py LIGHT_MARK_LEVELS). Standard leaves the
# second look off. Measured on synthetic marks and real scans, see
# Knowledge/CRATOR/05_Decisions/ADR-019 - Light Marks Setting.md.
LIGHT_MARK_LEVEL_PARAMS = {
    "sensitive": {
        "INK_DROP": 45,
        "MIN_INK_RATIO": 0.03,
        "MIN_CONTRAST": 0.03,
        "INNER_MARGIN_RATIO": 0.2,
    },
    "very-sensitive": {
        "INK_DROP": 35,
        "MIN_INK_RATIO": 0.03,
        "MIN_CONTRAST": 0.03,
        "INNER_MARGIN_RATIO": 0.2,
    },
}
