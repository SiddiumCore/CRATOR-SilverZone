"""Sanity check of a sheet straightened with a "legacy" validation template.

CropOnMarkers can latch onto false markers; this rejects crops that are blank,
too small, the wrong shape, rotated or lopsided before they are read.
"""

from __future__ import annotations

import cv2
import numpy as np

from src.log import logger


def is_valid_crop(image) -> bool:
    """
    Check if cropped image is valid (not blank, correct aspect ratio, skewed, etc.)
    
    This detects bad crops from CropOnMarkers when it finds false positive markers.
    
    Returns:
        True if image appears to be a valid OMR sheet crop
        False if image is blank, wrong size, wrong aspect ratio, or skewed
    """
    if image is None:
        return False
    
    height, width = image.shape[:2]
    
    # Check 1: Minimum size (at least 500x500)
    if height < 500 or width < 500:
        logger.debug(f"Invalid crop: too small ({width}x{height})")
        return False
    
    # Check 2: Aspect ratio (OMR sheets are ~1.4 ratio, allow 1.0-2.0)
    aspect_ratio = height / width
    if aspect_ratio < 1.0 or aspect_ratio > 2.0:
        logger.debug(f"Invalid crop: wrong aspect ratio ({aspect_ratio:.2f})")
        return False
    
    # Record overall brightness for diagnostics, but do not reject on brightness alone.
    # Valid OMR sheets can contain a large unprinted information area and therefore
    # have a mean above 240 (as Input_2.jpeg does after a correct marker crop).
    # Uniform/false crops are still rejected by the standard-deviation and edge
    # density checks below.
    mean_val = np.mean(image)
    logger.debug(f"Crop brightness mean={mean_val:.1f}")
    
    # Check 4: No content (std dev < 15 means uniform image - raised from 10)
    std_val = np.std(image)
    if std_val < 15:
        logger.debug(f"Invalid crop: no content (std={std_val:.1f})")
        return False
    
    # Check 5: Edge density - OMR sheets should have reasonable edge content
    # Use Canny edge detection to find edges
    edges = cv2.Canny(image, 50, 150)
    edge_density = np.sum(edges > 0) / (height * width)
    
    # Too few edges (< 1.5%) means blank or bad crop - raised from 1%
    if edge_density < 0.015:
        logger.debug(f"Invalid crop: too few edges (density={edge_density:.4f})")
        return False
    
    # Too many edges (> 18%) usually means noise or bad scan - lowered from 20%
    if edge_density > 0.18:
        logger.debug(f"Invalid crop: too many edges/noise (density={edge_density:.4f})")
        return False
    
    # Check 6: Content distribution - detect if content is concentrated in corners/edges
    # This catches skewed images where content is pushed to one side
    h_third = height // 3
    w_third = width // 3
    
    # Divide image into 9 regions (3x3 grid)
    regions = []
    for i in range(3):
        for j in range(3):
            region = image[i*h_third:(i+1)*h_third, j*w_third:(j+1)*w_third]
            region_mean = np.mean(region)
            regions.append(region_mean)
    
    # Check if center region is too empty compared to edges (skew indicator)
    center_mean = regions[4]  # Center region
    edge_means = [regions[i] for i in [0, 1, 2, 3, 5, 6, 7, 8]]  # All edges
    avg_edge_mean = np.mean(edge_means)
    
    # If center is much brighter (emptier) than edges, likely skewed (lowered from 50 to 40)
    if center_mean > avg_edge_mean + 40:
        logger.debug(f"Invalid crop: content concentrated at edges (center={center_mean:.1f}, edges={avg_edge_mean:.1f})")
        return False
    
    # Check 7: Detect extreme skew by checking if corners are too dark/bright
    corner_size = min(100, height // 10, width // 10)
    corners = [
        image[0:corner_size, 0:corner_size],  # Top-left
        image[0:corner_size, -corner_size:],  # Top-right
        image[-corner_size:, 0:corner_size],  # Bottom-left
        image[-corner_size:, -corner_size:]   # Bottom-right
    ]
    
    corner_means = [np.mean(corner) for corner in corners]
    corner_variance = np.std(corner_means)
    
    # If corners have very different brightness, likely bad crop/skew (lowered from 60 to 45)
    if corner_variance > 45:
        logger.debug(f"Invalid crop: corners have inconsistent brightness (variance={corner_variance:.1f})")
        return False
    
    # Check 8: Rotation/Skew Detection using Hough Line Transform
    # This is the most direct way to detect if the image content is rotated
    try:
        # Use edges we already computed
        lines = cv2.HoughLinesP(edges, 1, np.pi/180, threshold=100, minLineLength=100, maxLineGap=10)
        
        if lines is not None and len(lines) > 5:  # Need at least 5 lines for reliable detection
            angles = []
            for line in lines:
                x1, y1, x2, y2 = line[0]
                angles.append(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
            # Each line's turn away from the nearest axis (-45..45 degrees): a sheet's horizontal and
            # vertical lines both measure about 0. The angles themselves were used until 1 November
            # 2026: an upright sheet with many vertical lines (box edges, the marker strip, long pen
            # strokes) then spread over 0 and 90 degrees (std above 35) and was refused, 374 of the
            # owner's 2,727 MBDL001 sheets; their turns spread at most 13.6 degrees (99%: 1.9).
            turns = (np.asarray(angles) + 45.0) % 90.0 - 45.0
            median_turn = float(np.median(turns))

            # OMR sheets should be mostly horizontal/vertical (within ±15 degrees)
            if abs(median_turn) > 15:  # More than 15° rotation
                logger.debug(f"Invalid crop: content is rotated (median turn={median_turn:.1f}°)")
                return False

            # Lines turned in many different directions: chaotic/skewed content (evenly spread turns: about 26°)
            turn_std = float(np.std(turns))
            if turn_std > 20:
                logger.debug(f"Invalid crop: inconsistent line angles (std of turns={turn_std:.1f}°)")
                return False
    except Exception as e:
        logger.debug(f"Rotation detection failed (non-critical): {e}")
        # Don't reject on detection failure, continue with other checks
    
    # Check 9: More strict center/edge ratio check
    # Calculate ratio instead of absolute difference
    if avg_edge_mean > 0:
        center_edge_ratio = center_mean / avg_edge_mean
        # If center is 20% brighter than edges, likely bad crop
        if center_edge_ratio > 1.2:
            logger.debug(f"Invalid crop: center too bright vs edges (ratio={center_edge_ratio:.2f})")
            return False
    
    return True
