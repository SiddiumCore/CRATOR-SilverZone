import os
from collections import defaultdict
from typing import Any

import cv2
import numpy as np

import src.constants as constants
from src.utils.image import CLAHE_HELPER, ImageUtils
from src.utils.interaction import InteractionUtils


# Average bubble darkness remains the primary detector. These conservative
# center-ink thresholds are only used when that detector finds no marked option,
# allowing thin slashes, crosses, hashes, and lightly drawn loops to be recorded.
# They are the defaults of the tuning config's ``stroke_params``.
STROKE_DARK_PIXEL_THRESHOLD = 180
STROKE_MIN_INK_RATIO = 0.04
STROKE_MIN_CONTRAST = 0.03
STROKE_INNER_MARGIN_RATIO = 0.22

STROKE_PARAM_DEFAULTS = {
    "DARK_PIXEL_THRESHOLD": STROKE_DARK_PIXEL_THRESHOLD,
    "MIN_INK_RATIO": STROKE_MIN_INK_RATIO,
    "MIN_CONTRAST": STROKE_MIN_CONTRAST,
    "INNER_MARGIN_RATIO": STROKE_INNER_MARGIN_RATIO,
}
LIGHT_MARK_PARAM_KEYS = (
    "INK_DROP",
    "MIN_INK_RATIO",
    "MIN_CONTRAST",
    "INNER_MARGIN_RATIO",
)
# The question's paper level for the Light marks look: this percentile of the
# pixels inside its bubbles (marks and printed rings are darker, so 90% is paper).
LIGHT_MARK_PAPER_PERCENTILE = 90


def _config_section(tuning_config, name):
    """A tuning-config section as a plain dict ({} when the config has none)."""
    try:
        section = tuning_config.get(name)
    except (AttributeError, KeyError, TypeError):
        section = None
    return dict(section) if section else {}


def stroke_params(tuning_config):
    """Centre-ink fallback limits: ``stroke_params`` over the module defaults."""
    configured = _config_section(tuning_config, "stroke_params")
    return {
        key: configured[key] if configured.get(key) is not None else default
        for key, default in STROKE_PARAM_DEFAULTS.items()
    }


def light_mark_params(tuning_config):
    """Limits of the Light marks second look, or None when it is off (Standard)."""
    configured = _config_section(tuning_config, "light_marks")
    if not configured.get("enabled"):
        return None
    if any(configured.get(key) is None for key in LIGHT_MARK_PARAM_KEYS):
        return None
    return {key: configured[key] for key in LIGHT_MARK_PARAM_KEYS}


def resize_matrix(source_width, source_height, target_width, target_height):
    """3x3 matrix equivalent to cv2.resize's pixel-centre mapping."""
    scale_x = float(target_width) / float(source_width)
    scale_y = float(target_height) / float(source_height)
    return np.array(
        [
            [scale_x, 0.0, 0.5 * (scale_x - 1.0)],
            [0.0, scale_y, 0.5 * (scale_y - 1.0)],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )


def _get_pyplot():
    """Load Matplotlib only when level-6 diagnostic plots are requested."""

    import matplotlib.pyplot as pyplot

    # Preserve the figure size that was historically configured when
    # ``src.utils.image`` was imported.  Keeping it here avoids importing
    # Matplotlib (and building its font cache) during ordinary OMR processing.
    pyplot.rcParams["figure.figsize"] = (10.0, 8.0)
    return pyplot


class ImageInstanceOps:
    """Class to hold fine-tuned utilities for a group of images. One instance for each processing directory."""

    def __init__(self, tuning_config):
        super().__init__()
        self.tuning_config = tuning_config
        self.save_image_level = tuning_config.outputs.save_image_level
        self.save_img_list: Any = defaultdict(list)
        self.stroke_limits = stroke_params(tuning_config)
        self.light_mark_limits = light_mark_params(tuning_config)

    @staticmethod
    def get_bubble_stroke_score(
        bubble_image,
        inner_margin_ratio=STROKE_INNER_MARGIN_RATIO,
        dark_pixel_threshold=STROKE_DARK_PIXEL_THRESHOLD,
    ):
        """Return the dark-pixel ratio inside a bubble, excluding its printed ring."""
        if bubble_image is None or bubble_image.size == 0:
            return 0.0
        if bubble_image.ndim == 3:
            bubble_image = cv2.cvtColor(bubble_image, cv2.COLOR_BGR2GRAY)
        height, width = bubble_image.shape[:2]
        margin_y = max(1, int(round(height * inner_margin_ratio)))
        margin_x = max(1, int(round(width * inner_margin_ratio)))
        if height <= 2 * margin_y or width <= 2 * margin_x:
            return 0.0
        inner = bubble_image[margin_y : height - margin_y, margin_x : width - margin_x]
        return float(np.mean(inner < dark_pixel_threshold))

    @staticmethod
    def get_stroke_mark_flags(
        stroke_scores,
        min_ink_ratio=STROKE_MIN_INK_RATIO,
        min_contrast=STROKE_MIN_CONTRAST,
    ):
        """Find deliberate center ink relative to the cleanest option in a question."""
        if not stroke_scores:
            return []
        baseline = min(stroke_scores)
        return [
            score >= min_ink_ratio and score - baseline >= min_contrast
            for score in stroke_scores
        ]

    @staticmethod
    def _plausible_light_marks(flags):
        """At least one mark and at most half of the options: when half a
        question or more looks darker, that is shading or print, not marks."""
        marked = sum(1 for flag in flags if flag)
        return marked >= 1 and marked * 2 <= len(flags)

    def get_light_mark_flags(self, images, params):
        """Second look at a question the reading left blank (Light marks setting).

        Only called for questions where neither the average darkness nor the
        centre-ink fallback found a mark, so it can fill a blank answer but
        never change one. Ink is measured against the question's own paper
        (a pixel counts when it is ``INK_DROP`` darker), so light pen strokes
        count on white or tinted paper alike, and closer to the printed ring
        than the fallback looks, so circles drawn inside a bubble count. As in
        the fallback, a mark must stand out from the cleanest option, so
        printed rings and letters that every option has do not count.
        Measured on synthetic marks and real scans (ADR-019): a lower darkness
        jump between the options was tried as well; it only added smudges.
        ``images``: the question's bubble crops of the normalized page.
        """
        count = len(images)
        if count < 2:
            return [False] * count
        inner_regions = []
        for image in images:
            height, width = image.shape[:2]
            margin_y = max(1, int(round(height * params["INNER_MARGIN_RATIO"])))
            margin_x = max(1, int(round(width * params["INNER_MARGIN_RATIO"])))
            inner_regions.append(
                image[margin_y : height - margin_y, margin_x : width - margin_x]
            )
        pixels = [region.ravel() for region in inner_regions if region.size]
        if not pixels:
            return [False] * count
        paper = float(
            np.percentile(np.concatenate(pixels), LIGHT_MARK_PAPER_PERCENTILE)
        )
        dark_below = paper - params["INK_DROP"]
        scores = [
            float(np.mean(region < dark_below)) if region.size else 0.0
            for region in inner_regions
        ]
        flags = self.get_stroke_mark_flags(
            scores, params["MIN_INK_RATIO"], params["MIN_CONTRAST"]
        )
        if self._plausible_light_marks(flags):
            return flags
        return [False] * count

    def apply_preprocessors(self, file_path, in_omr, template, context=None):
        """Resize and run the template pre-processors.

        When ``context`` is a dict, it receives ``matrix`` (3x3, original-image
        pixels -> aligned-image pixels) and ``aligned_shape``. Geometric
        pre-processors expose their per-call warp as ``last_transform``;
        filters without one are treated as the identity.
        """
        tuning_config = self.tuning_config
        source_height, source_width = in_omr.shape[:2]
        processing_width = tuning_config.dimensions.processing_width
        processing_height = tuning_config.dimensions.processing_height
        # resize to conform to template
        in_omr = ImageUtils.resize_util(
            in_omr,
            processing_width,
            processing_height,
        )
        matrix = resize_matrix(
            source_width, source_height, processing_width, processing_height
        )

        # run pre_processors in sequence
        for pre_processor in template.pre_processors:
            in_omr = pre_processor.apply_filter(in_omr, file_path)
            if in_omr is None:
                break
            transform = getattr(pre_processor, "last_transform", None)
            if transform is not None:
                matrix = np.asarray(transform, dtype=np.float64) @ matrix
        if context is not None and in_omr is not None:
            context["matrix"] = matrix
            context["aligned_shape"] = tuple(in_omr.shape[:2])
            context["source_shape"] = (source_height, source_width)
        return in_omr

    def read_omr_response(
        self, template, image, name, save_dir=None, field_stats=None, draw=True
    ):
        """Read every field block.

        ``field_stats`` (optional dict) receives, per field label, a tuple of
        ``(marked_count, threshold_margin, stroke_fallback_used,
        light_mark_used)`` for review and confidence flags; the last is True
        when only the Light marks second look found the mark(s).
        ``draw=False`` skips building the annotated image (the returned
        ``final_marked`` is then the plain normalized page). Neither option
        changes which bubbles are detected.
        """
        config = self.tuning_config
        auto_align = config.alignment_params.auto_align
        stroke_limits = self.stroke_limits
        light_limits = self.light_mark_limits
        try:
            img = image.copy()
            # origDim = img.shape[:2]
            img = ImageUtils.resize_util(
                img, template.page_dimensions[0], template.page_dimensions[1]
            )
            if img.max() > img.min():
                img = ImageUtils.normalize_util(img)
            # Processing copies
            transp_layer = img.copy()
            final_marked = img.copy()

            morph = img.copy()
            self.append_save_img(3, morph)

            if auto_align:
                # Note: clahe is good for morphology, bad for thresholding
                morph = CLAHE_HELPER.apply(morph)
                self.append_save_img(3, morph)
                # Remove shadows further, make columns/boxes darker (less gamma)
                morph = ImageUtils.adjust_gamma(
                    morph, config.threshold_params.GAMMA_LOW
                )
                # TODO: all numbers should come from either constants or config
                _, morph = cv2.threshold(morph, 220, 220, cv2.THRESH_TRUNC)
                morph = ImageUtils.normalize_util(morph)
                self.append_save_img(3, morph)
                if config.outputs.show_image_level >= 4:
                    InteractionUtils.show("morph1", morph, 0, 1, config)

            # Move them to data class if needed
            # Overlay Transparencies
            alpha = 0.65
            omr_response = {}
            multi_marked, multi_roll = 0, 0

            # TODO Make this part useful for visualizing status checks
            # blackVals=[0]
            # whiteVals=[255]

            if config.outputs.show_image_level >= 5:
                all_c_box_vals = {"int": [], "mcq": []}
                # TODO: simplify this logic
                q_nums = {"int": [], "mcq": []}

            # Find Shifts for the field_blocks --> Before calculating threshold!
            if auto_align:
                # print("Begin Alignment")
                # Open : erode then dilate
                v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 10))
                morph_v = cv2.morphologyEx(
                    morph, cv2.MORPH_OPEN, v_kernel, iterations=3
                )
                _, morph_v = cv2.threshold(morph_v, 200, 200, cv2.THRESH_TRUNC)
                morph_v = 255 - ImageUtils.normalize_util(morph_v)

                if config.outputs.show_image_level >= 3:
                    InteractionUtils.show(
                        "morphed_vertical", morph_v, 0, 1, config=config
                    )

                # InteractionUtils.show("morph1",morph,0,1,config=config)
                # InteractionUtils.show("morphed_vertical",morph_v,0,1,config=config)

                self.append_save_img(3, morph_v)

                morph_thr = 60  # for Mobile images, 40 for scanned Images
                _, morph_v = cv2.threshold(morph_v, morph_thr, 255, cv2.THRESH_BINARY)
                # kernel best tuned to 5x5 now
                morph_v = cv2.erode(morph_v, np.ones((5, 5), np.uint8), iterations=2)

                self.append_save_img(3, morph_v)
                # h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (10, 2))
                # morph_h = cv2.morphologyEx(morph, cv2.MORPH_OPEN, h_kernel, iterations=3)
                # ret, morph_h = cv2.threshold(morph_h,200,200,cv2.THRESH_TRUNC)
                # morph_h = 255 - normalize_util(morph_h)
                # InteractionUtils.show("morph_h",morph_h,0,1,config=config)
                # _, morph_h = cv2.threshold(morph_h,morph_thr,255,cv2.THRESH_BINARY)
                # morph_h = cv2.erode(morph_h,  np.ones((5,5),np.uint8), iterations = 2)
                if config.outputs.show_image_level >= 3:
                    InteractionUtils.show(
                        "morph_thr_eroded", morph_v, 0, 1, config=config
                    )

                self.append_save_img(6, morph_v)

                # template relative alignment code
                for field_block in template.field_blocks:
                    s, d = field_block.origin, field_block.dimensions

                    match_col, max_steps, align_stride, thk = map(
                        config.alignment_params.get,
                        [
                            "match_col",
                            "max_steps",
                            "stride",
                            "thickness",
                        ],
                    )
                    shift, steps = 0, 0
                    while steps < max_steps:
                        left_mean = np.mean(
                            morph_v[
                                s[1] : s[1] + d[1],
                                s[0] + shift - thk : -thk + s[0] + shift + match_col,
                            ]
                        )
                        right_mean = np.mean(
                            morph_v[
                                s[1] : s[1] + d[1],
                                s[0]
                                + shift
                                - match_col
                                + d[0]
                                + thk : thk
                                + s[0]
                                + shift
                                + d[0],
                            ]
                        )

                        # For demonstration purposes-
                        # if(field_block.name == "int1"):
                        #     ret = morph_v.copy()
                        #     cv2.rectangle(ret,
                        #                   (s[0]+shift-thk,s[1]),
                        #                   (s[0]+shift+thk+d[0],s[1]+d[1]),
                        #                   constants.CLR_WHITE,
                        #                   3)
                        #     appendSaveImg(6,ret)
                        # print(shift, left_mean, right_mean)
                        left_shift, right_shift = left_mean > 100, right_mean > 100
                        if left_shift:
                            if right_shift:
                                break
                            else:
                                shift -= align_stride
                        else:
                            if right_shift:
                                shift += align_stride
                            else:
                                break
                        steps += 1

                    field_block.shift = shift
                    # print("Aligned field_block: ",field_block.name,"Corrected Shift:",
                    #   field_block.shift,", dimensions:", field_block.dimensions,
                    #   "origin:", field_block.origin,'\n')
                # print("End Alignment")

            final_align = None
            if config.outputs.show_image_level >= 2:
                initial_align = self.draw_template_layout(img, template, shifted=False)
                final_align = self.draw_template_layout(
                    img, template, shifted=True, draw_qvals=True
                )
                # appendSaveImg(4,mean_vals)
                self.append_save_img(2, initial_align)
                self.append_save_img(2, final_align)

                if auto_align:
                    final_align = np.hstack((initial_align, final_align))
            self.append_save_img(5, img)

            # Get mean bubbleValues n other stats
            all_q_vals, all_q_strip_arrs, all_q_std_vals = [], [], []
            all_q_stroke_scores = []
            total_q_strip_no = 0
            for field_block in template.field_blocks:
                box_w, box_h = field_block.bubble_dimensions
                q_std_vals = []
                for field_block_bubbles in field_block.traverse_bubbles:
                    q_strip_vals = []
                    for pt in field_block_bubbles:
                        # shifted
                        x, y = (pt.x + field_block.shift, pt.y)
                        rect = [y, y + box_h, x, x + box_w]
                        bubble_image = img[rect[0] : rect[1], rect[2] : rect[3]]
                        q_strip_vals.append(
                            cv2.mean(bubble_image)[0]
                            # detectCross(img, rect) ? 100 : 0
                        )
                        all_q_stroke_scores.append(
                            self.get_bubble_stroke_score(
                                bubble_image,
                                stroke_limits["INNER_MARGIN_RATIO"],
                                stroke_limits["DARK_PIXEL_THRESHOLD"],
                            )
                        )
                    q_std_vals.append(round(np.std(q_strip_vals), 2))
                    all_q_strip_arrs.append(q_strip_vals)
                    # _, _, _ = get_global_threshold(q_strip_vals, "QStrip Plot",
                    #   plot_show=False, sort_in_plot=True)
                    # hist = getPlotImg()
                    # InteractionUtils.show("QStrip "+field_block_bubbles[0].field_label, hist, 0, 1,config=config)
                    all_q_vals.extend(q_strip_vals)
                    # print(total_q_strip_no, field_block_bubbles[0].field_label, q_std_vals[len(q_std_vals)-1])
                    total_q_strip_no += 1
                all_q_std_vals.extend(q_std_vals)

            global_std_thresh, _, _ = self.get_global_threshold(
                all_q_std_vals
            )  # , "Q-wise Std-dev Plot", plot_show=True, sort_in_plot=True)
            # plt.show()
            # hist = getPlotImg()
            # InteractionUtils.show("StdHist", hist, 0, 1,config=config)

            # Note: Plotting takes Significant times here --> Change Plotting args
            # to support show_image_level
            # , "Mean Intensity Histogram",plot_show=True, sort_in_plot=True)
            global_thr, _, _ = self.get_global_threshold(all_q_vals, looseness=4)

            # logger.info(
            #     f"Thresholding: \tglobal_thr: {round(global_thr, 2)} \tglobal_std_THR: {round(global_std_thresh, 2)}\t{'(Looks like a Xeroxed OMR)' if (global_thr == 255) else ''}"
            # )
            # plt.show()
            # hist = getPlotImg()
            # InteractionUtils.show("StdHist", hist, 0, 1,config=config)

            # if(config.outputs.show_image_level>=1):
            #     hist = getPlotImg()
            #     InteractionUtils.show("Hist", hist, 0, 1,config=config)
            #     appendSaveImg(4,hist)
            #     appendSaveImg(5,hist)
            #     appendSaveImg(2,hist)

            per_omr_threshold_avg, total_q_strip_no, total_q_box_no = 0, 0, 0
            for field_block in template.field_blocks:
                block_q_strip_no = 1
                box_w, box_h = field_block.bubble_dimensions
                shift = field_block.shift
                s, d = field_block.origin, field_block.dimensions
                key = field_block.name[:3]
                # cv2.rectangle(final_marked,(s[0]+shift,s[1]),(s[0]+shift+d[0],
                #   s[1]+d[1]),CLR_BLACK,3)
                for field_block_bubbles in field_block.traverse_bubbles:
                    # All Black or All White case
                    no_outliers = all_q_std_vals[total_q_strip_no] < global_std_thresh
                    # print(total_q_strip_no, field_block_bubbles[0].field_label,
                    #   all_q_std_vals[total_q_strip_no], "no_outliers:", no_outliers)
                    per_q_strip_threshold = self.get_local_threshold(
                        all_q_strip_arrs[total_q_strip_no],
                        global_thr,
                        no_outliers,
                        f"Mean Intensity Histogram for {key}.{field_block_bubbles[0].field_label}.{block_q_strip_no}",
                        config.outputs.show_image_level >= 6,
                    )
                    # print(field_block_bubbles[0].field_label,key,block_q_strip_no, "THR: ",
                    #   round(per_q_strip_threshold,2))
                    per_omr_threshold_avg += per_q_strip_threshold

                    # Note: Little debugging visualization - view the particular Qstrip
                    # if(
                    #     0
                    #     # or "q17" in (field_block_bubbles[0].field_label)
                    #     # or (field_block_bubbles[0].field_label+str(block_q_strip_no))=="q15"
                    #  ):
                    #     st, end = qStrip
                    #     InteractionUtils.show("QStrip: "+key+"-"+str(block_q_strip_no),
                    #     img[st[1] : end[1], st[0]+shift : end[0]+shift],0,config=config)

                    # Preserve the established average-fill detector. If it sees
                    # no option, fall back to center ink so thin marks are not lost.
                    q_box_end = total_q_box_no + len(field_block_bubbles)
                    mean_mark_flags = [
                        per_q_strip_threshold > value
                        for value in all_q_vals[total_q_box_no:q_box_end]
                    ]
                    if any(mean_mark_flags):
                        marked_flags = mean_mark_flags
                    else:
                        marked_flags = self.get_stroke_mark_flags(
                            all_q_stroke_scores[total_q_box_no:q_box_end],
                            stroke_limits["MIN_INK_RATIO"],
                            stroke_limits["MIN_CONTRAST"],
                        )
                    stroke_fallback_used = (not any(mean_mark_flags)) and any(
                        marked_flags
                    )

                    # Light marks setting: a second look at a question the
                    # reading above leaves blank (it never changes an answer).
                    light_mark_used = False
                    if light_limits is not None and not any(marked_flags):
                        light_flags = self.get_light_mark_flags(
                            [
                                img[
                                    bubble.y : bubble.y + box_h,
                                    bubble.x + shift : bubble.x + shift + box_w,
                                ]
                                for bubble in field_block_bubbles
                            ],
                            light_limits,
                        )
                        if any(light_flags):
                            marked_flags = light_flags
                            light_mark_used = True

                    if field_stats is not None:
                        strip_values = all_q_vals[total_q_box_no:q_box_end]
                        margin = (
                            min(
                                abs(per_q_strip_threshold - value)
                                for value in strip_values
                            )
                            if strip_values
                            else 0.0
                        )
                        field_stats[field_block_bubbles[0].field_label] = (
                            sum(1 for flag in marked_flags if flag),
                            round(float(margin), 1),
                            stroke_fallback_used,
                            light_mark_used,
                        )

                    # TODO: get rid of total_q_box_no
                    detected_bubbles = []
                    for bubble, bubble_is_marked in zip(
                        field_block_bubbles, marked_flags
                    ):
                        x, y, field_value = (
                            bubble.x + field_block.shift,
                            bubble.y,
                            bubble.field_value,
                        )
                        total_q_box_no += 1
                        if not draw:
                            if bubble_is_marked:
                                detected_bubbles.append(bubble)
                            continue
                        if bubble_is_marked:
                            detected_bubbles.append(bubble)
                            cv2.rectangle(
                                final_marked,
                                (int(x + box_w / 12), int(y + box_h / 12)),
                                (
                                    int(x + box_w - box_w / 12),
                                    int(y + box_h - box_h / 12),
                                ),
                                constants.CLR_DARK_GRAY,
                                3,
                            )

                            cv2.putText(
                                final_marked,
                                str(field_value),
                                (x, y),
                                cv2.FONT_HERSHEY_SIMPLEX,
                                constants.TEXT_SIZE,
                                (20, 20, 10),
                                int(1 + 3.5 * constants.TEXT_SIZE),
                            )
                        else:
                            cv2.rectangle(
                                final_marked,
                                (int(x + box_w / 10), int(y + box_h / 10)),
                                (
                                    int(x + box_w - box_w / 10),
                                    int(y + box_h - box_h / 10),
                                ),
                                constants.CLR_GRAY,
                                -1,
                            )

                    for bubble in detected_bubbles:
                        field_label, field_value = (
                            bubble.field_label,
                            bubble.field_value,
                        )
                        # Only send rolls multi-marked in the directory
                        multi_marked_local = field_label in omr_response
                        omr_response[field_label] = (
                            (omr_response[field_label] + field_value)
                            if multi_marked_local
                            else field_value
                        )
                        # TODO: generalize this into identifier
                        # multi_roll = multi_marked_local and "Roll" in str(q)
                        multi_marked = multi_marked or multi_marked_local

                    if len(detected_bubbles) == 0:
                        field_label = field_block_bubbles[0].field_label
                        omr_response[field_label] = field_block.empty_val

                    if config.outputs.show_image_level >= 5:
                        if key in all_c_box_vals:
                            q_nums[key].append(f"{key[:2]}_c{str(block_q_strip_no)}")
                            all_c_box_vals[key].append(
                                all_q_strip_arrs[total_q_strip_no]
                            )

                    block_q_strip_no += 1
                    total_q_strip_no += 1
                # /for field_block

            per_omr_threshold_avg /= max(1, total_q_strip_no)
            per_omr_threshold_avg = round(per_omr_threshold_avg, 2)
            # Translucent
            if draw:
                cv2.addWeighted(
                    final_marked, alpha, transp_layer, 1 - alpha, 0, final_marked
                )
            # Box types
            if config.outputs.show_image_level >= 6:
                plt = _get_pyplot()
                # plt.draw()
                f, axes = plt.subplots(len(all_c_box_vals), sharey=True)
                f.canvas.manager.set_window_title(name)
                ctr = 0
                type_name = {
                    "int": "Integer",
                    "mcq": "MCQ",
                    "med": "MED",
                    "rol": "Roll",
                }
                for k, boxvals in all_c_box_vals.items():
                    axes[ctr].title.set_text(type_name[k] + " Type")
                    axes[ctr].boxplot(boxvals)
                    # thrline=axes[ctr].axhline(per_omr_threshold_avg,color='red',ls='--')
                    # thrline.set_label("Average THR")
                    axes[ctr].set_ylabel("Intensity")
                    axes[ctr].set_xticklabels(q_nums[k])
                    # axes[ctr].legend()
                    ctr += 1
                # imshow will do the waiting
                plt.tight_layout(pad=0.5)
                plt.show()

            if config.outputs.show_image_level >= 3 and final_align is not None:
                final_align = ImageUtils.resize_util_h(
                    final_align, int(config.dimensions.display_height)
                )
                # [final_align.shape[1],0])
                InteractionUtils.show(
                    "Template Alignment Adjustment", final_align, 0, 0, config=config
                )

            if config.outputs.save_detections and save_dir is not None:
                if multi_roll:
                    save_dir = save_dir.joinpath("_MULTI_")
                image_path = str(save_dir.joinpath(name))
                ImageUtils.save_img(image_path, final_marked)

            self.append_save_img(2, final_marked)

            if save_dir is not None:
                for i in range(config.outputs.save_image_level):
                    self.save_image_stacks(i + 1, name, save_dir)

            return omr_response, final_marked, multi_marked, multi_roll

        except Exception as e:
            raise e

    @staticmethod
    def draw_template_layout(img, template, shifted=True, draw_qvals=False, border=-1):
        img = ImageUtils.resize_util(
            img, template.page_dimensions[0], template.page_dimensions[1]
        )
        final_align = img.copy()
        for field_block in template.field_blocks:
            s, d = field_block.origin, field_block.dimensions
            box_w, box_h = field_block.bubble_dimensions
            shift = field_block.shift
            if shifted:
                cv2.rectangle(
                    final_align,
                    (s[0] + shift, s[1]),
                    (s[0] + shift + d[0], s[1] + d[1]),
                    constants.CLR_BLACK,
                    3,
                )
            else:
                cv2.rectangle(
                    final_align,
                    (s[0], s[1]),
                    (s[0] + d[0], s[1] + d[1]),
                    constants.CLR_BLACK,
                    3,
                )
            for field_block_bubbles in field_block.traverse_bubbles:
                for pt in field_block_bubbles:
                    x, y = (pt.x + field_block.shift, pt.y) if shifted else (pt.x, pt.y)
                    cv2.rectangle(
                        final_align,
                        (int(x + box_w / 10), int(y + box_h / 10)),
                        (int(x + box_w - box_w / 10), int(y + box_h - box_h / 10)),
                        constants.CLR_GRAY,
                        border,
                    )
                    if draw_qvals:
                        rect = [y, y + box_h, x, x + box_w]
                        cv2.putText(
                            final_align,
                            f"{int(cv2.mean(img[rect[0] : rect[1], rect[2] : rect[3]])[0])}",
                            (rect[2] + 2, rect[0] + (box_h * 2) // 3),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.6,
                            constants.CLR_BLACK,
                            2,
                        )
            if shifted:
                text_in_px = cv2.getTextSize(
                    field_block.name, cv2.FONT_HERSHEY_SIMPLEX, constants.TEXT_SIZE, 4
                )
                cv2.putText(
                    final_align,
                    field_block.name,
                    (int(s[0] + d[0] - text_in_px[0][0]), int(s[1] - text_in_px[0][1])),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    constants.TEXT_SIZE,
                    constants.CLR_BLACK,
                    4,
                )
        return final_align

    def get_global_threshold(
        self,
        q_vals_orig,
        plot_title=None,
        plot_show=True,
        sort_in_plot=True,
        looseness=1,
    ):
        """
        Note: Cannot assume qStrip has only-gray or only-white bg
            (in which case there is only one jump).
        So there will be either 1 or 2 jumps.
        1 Jump :
                ......
                ||||||
                ||||||  <-- risky THR
                ||||||  <-- safe THR
            ....||||||
            ||||||||||

        2 Jumps :
                ......
                |||||| <-- wrong THR
            ....||||||
            |||||||||| <-- safe THR
            ..||||||||||
            ||||||||||||

        The abstract "First LARGE GAP" is perfect for this.
        Current code is considering ONLY TOP 2 jumps(>= MIN_GAP) to be big,
            gives the smaller one

        """
        config = self.tuning_config
        PAGE_TYPE_FOR_THRESHOLD, MIN_JUMP, JUMP_DELTA = map(
            config.threshold_params.get,
            [
                "PAGE_TYPE_FOR_THRESHOLD",
                "MIN_JUMP",
                "JUMP_DELTA",
            ],
        )

        global_default_threshold = (
            constants.GLOBAL_PAGE_THRESHOLD_WHITE
            if PAGE_TYPE_FOR_THRESHOLD == "white"
            else constants.GLOBAL_PAGE_THRESHOLD_BLACK
        )

        # Sort the Q bubbleValues
        # TODO: Change var name of q_vals
        q_vals = sorted(q_vals_orig)
        # Find the FIRST LARGE GAP and set it as threshold:
        ls = (looseness + 1) // 2
        l = len(q_vals) - ls
        max1, thr1 = MIN_JUMP, global_default_threshold
        for i in range(ls, l):
            jump = q_vals[i + ls] - q_vals[i - ls]
            if jump > max1:
                max1 = jump
                thr1 = q_vals[i - ls] + jump / 2

        # NOTE: thr2 is deprecated, thus is JUMP_DELTA
        # Make use of the fact that the JUMP_DELTA(Vertical gap ofc) between
        # values at detected jumps would be atleast 20
        max2, thr2 = MIN_JUMP, global_default_threshold
        # Requires atleast 1 gray box to be present (Roll field will ensure this)
        for i in range(ls, l):
            jump = q_vals[i + ls] - q_vals[i - ls]
            new_thr = q_vals[i - ls] + jump / 2
            if jump > max2 and abs(thr1 - new_thr) > JUMP_DELTA:
                max2 = jump
                thr2 = new_thr
        # global_thr = min(thr1,thr2)
        global_thr, j_low, j_high = thr1, thr1 - max1 // 2, thr1 + max1 // 2

        # # For normal images
        # thresholdRead =  116
        # if(thr1 > thr2 and thr2 > thresholdRead):
        #     print("Note: taking safer thr line.")
        #     global_thr, j_low, j_high = thr2, thr2 - max2//2, thr2 + max2//2

        if plot_title:
            plt = _get_pyplot()
            _, ax = plt.subplots()
            ax.bar(range(len(q_vals_orig)), q_vals if sort_in_plot else q_vals_orig)
            ax.set_title(plot_title)
            thrline = ax.axhline(global_thr, color="green", ls="--", linewidth=5)
            thrline.set_label("Global Threshold")
            thrline = ax.axhline(thr2, color="red", ls=":", linewidth=3)
            thrline.set_label("THR2 Line")
            # thrline=ax.axhline(j_low,color='red',ls='-.', linewidth=3)
            # thrline=ax.axhline(j_high,color='red',ls='-.', linewidth=3)
            # thrline.set_label("Boundary Line")
            # ax.set_ylabel("Mean Intensity")
            ax.set_ylabel("Values")
            ax.set_xlabel("Position")
            ax.legend()
            if plot_show:
                plt.title(plot_title)
                plt.show()

        return global_thr, j_low, j_high

    def get_local_threshold(
        self, q_vals, global_thr, no_outliers, plot_title=None, plot_show=True
    ):
        """
        TODO: Update this documentation too-
        //No more - Assumption : Colwise background color is uniformly gray or white,
                but not alternating. In this case there is atmost one jump.

        0 Jump :
                        <-- safe THR?
            .......
            ...|||||||
            ||||||||||  <-- safe THR?
        // How to decide given range is above or below gray?
            -> global q_vals shall absolutely help here. Just run same function
                on total q_vals instead of colwise _//
        How to decide it is this case of 0 jumps

        1 Jump :
                ......
                ||||||
                ||||||  <-- risky THR
                ||||||  <-- safe THR
            ....||||||
            ||||||||||

        """
        config = self.tuning_config
        # Sort the Q bubbleValues
        q_vals = sorted(q_vals)

        # Small no of pts cases:
        # base case: 1 or 2 pts
        if len(q_vals) < 3:
            thr1 = (
                global_thr
                if np.max(q_vals) - np.min(q_vals) < config.threshold_params.MIN_GAP
                else np.mean(q_vals)
            )
        else:
            # qmin, qmax, qmean, qstd = round(np.min(q_vals),2), round(np.max(q_vals),2),
            #   round(np.mean(q_vals),2), round(np.std(q_vals),2)
            # GVals = [round(abs(q-qmean),2) for q in q_vals]
            # gmean, gstd = round(np.mean(GVals),2), round(np.std(GVals),2)
            # # DISCRETION: Pretty critical factor in reading response
            # # Doesn't work well for small number of values.
            # DISCRETION = 2.7 # 2.59 was closest hit, 3.0 is too far
            # L2MaxGap = round(max([abs(g-gmean) for g in GVals]),2)
            # if(L2MaxGap > DISCRETION*gstd):
            #     no_outliers = False

            # # ^Stackoverflow method
            # print(field_label, no_outliers,"qstd",round(np.std(q_vals),2), "gstd", gstd,
            #   "Gaps in gvals",sorted([round(abs(g-gmean),2) for g in GVals],reverse=True),
            #   '\t',round(DISCRETION*gstd,2), L2MaxGap)

            # else:
            # Find the LARGEST GAP and set it as threshold: //(FIRST LARGE GAP)
            l = len(q_vals) - 1
            max1, thr1 = config.threshold_params.MIN_JUMP, 255
            for i in range(1, l):
                jump = q_vals[i + 1] - q_vals[i - 1]
                if jump > max1:
                    max1 = jump
                    thr1 = q_vals[i - 1] + jump / 2
            # print(field_label,q_vals,max1)

            confident_jump = (
                config.threshold_params.MIN_JUMP
                + config.threshold_params.CONFIDENT_SURPLUS
            )
            # If not confident, then only take help of global_thr
            if max1 < confident_jump:
                if no_outliers:
                    # All Black or All White case
                    thr1 = global_thr
                else:
                    # TODO: Low confidence parameters here
                    pass

            # if(thr1 == 255):
            #     print("Warning: threshold is unexpectedly 255! (Outlier Delta issue?)",plot_title)

        # Make a common plot function to show local and global thresholds
        if plot_show and plot_title is not None:
            plt = _get_pyplot()
            _, ax = plt.subplots()
            ax.bar(range(len(q_vals)), q_vals)
            thrline = ax.axhline(thr1, color="green", ls=("-."), linewidth=3)
            thrline.set_label("Local Threshold")
            thrline = ax.axhline(global_thr, color="red", ls=":", linewidth=5)
            thrline.set_label("Global Threshold")
            ax.set_title(plot_title)
            ax.set_ylabel("Bubble Mean Intensity")
            ax.set_xlabel("Bubble Number(sorted)")
            ax.legend()
            # TODO append QStrip to this plot-
            # appendSaveImg(6,getPlotImg())
            if plot_show:
                plt.show()
        return thr1

    def append_save_img(self, key, img):
        if self.save_image_level >= int(key):
            self.save_img_list[key].append(img.copy())

    def save_image_stacks(self, key, filename, save_dir):
        config = self.tuning_config
        if self.save_image_level >= int(key) and self.save_img_list[key] != []:
            name = os.path.splitext(filename)[0]
            result = np.hstack(
                tuple(
                    [
                        ImageUtils.resize_util_h(img, config.dimensions.display_height)
                        for img in self.save_img_list[key]
                    ]
                )
            )
            result = ImageUtils.resize_util(
                result,
                min(
                    len(self.save_img_list[key]) * config.dimensions.display_width // 3,
                    int(config.dimensions.display_width * 2.5),
                ),
            )
            ImageUtils.save_img(f"{save_dir}stack/{name}_{str(key)}_stack.jpg", result)

    def reset_all_save_img(self):
        for i in range(self.save_image_level):
            self.save_img_list[i + 1] = []
