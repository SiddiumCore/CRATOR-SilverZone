/**
 * A sheet's picture refused for a moment is asked again by itself (WINDOW2 item 3: the batch's list being updated as a
 * reading, a finish step or a move ended answered 409, and the viewer kept a broken picture with "the image file may
 * have been moved"). Only a definite answer is said as an error.
 */

/** How many times a picture refused for a moment is asked again (about 20 s in all: a list being updated at 1 lakh
 * sheets, a finish step ending). */
export const PICTURE_TRIES = 10;

/** While the agent says the batch's list is being updated (a reading or corrections added to it: 26 s measured at
 * 1,09,080 sheets after a whole reading), the picture is asked again every second for up to this many tries
 * (10 minutes): the tries follow the update, not a fixed count. */
export const PICTURE_TRIES_WHILE_UPDATING = 600;

/** How long the viewer waits before try ``n`` (0-based): 0.4, 0.8, 1.6, 3.2, then 4 s. */
export const pictureDelay = (n: number) => Math.min(4000, 400 * 2 ** Math.min(n, 4));

/** A picture answer that may be different a moment later: the list being updated (409), the agent busy or restarting
 * (429, 5xx), no answer at all (0). A 404 (the scan is not available, the sheet is not in the run) is final. */
export const transientPicture = (status: number) => status === 0 || status === 409 || status === 429 || status >= 500;
