export const errors = {
  unauthorized: "Your sign-in has expired. Sign in again, then retry. Your entries are still here.",
  forbidden: "Your account cannot do this. Ask the owner to check your access.",
  bad_request: "Some details are not valid. Check the highlighted field and try again.",
  not_found: "This item could not be found. Refresh the page and try again.",
  unavailable: "The shop is unavailable. Check its settings and payment credentials.",
  shop_closed: "The shop is temporarily closed.",
  payment_unavailable: "Cashfree could not complete the check. Try again shortly.",
  order_not_found: "This order could not be found. Refresh the list and try again.",
  invoice_not_found: "No invoice is available for this order yet.",
  invoice_fields_invalid: "Review the order's billing details before issuing its invoice.",
  invoice_unavailable: "Enable invoicing and confirm the seller details and LUT before issuing this invoice.",
  not_allowed: "This action is no longer available. Refresh the item and check its status.",
  release_first: "This licence is active on another PC. On that PC, open Settings → Licence → Move this licence to another PC, then activate here. If that PC no longer works, contact us.",
  no_moves_left: "No moves are left for this year. Reset moves or increase the allowance first.",
  not_activated: "This PC is already inactive. Refresh the licence details.",
  demo_busy: "Today's free demo limit has been reached. New free demos start again as the oldest of today's starts pass 24 hours.",
  demo_used_on_pc: "This PC has already used its free demo. Use Allow another demo to give it one more.",
  rate_limited: "Too many requests. Wait a little, then try again.",
  payload_too_large: "These details are too long. Shorten the notes and try again.",
  server_error: "The licence server could not finish this action. Try again. Your entries are still here."
};
export const confirmations = {
  pause: "Pause this licence? The school will lose scanning access when CRATOR next checks online. A PC that stays offline keeps working until it next connects.",
  resume: "Resume this licence? The school can scan again within its existing limits.",
  revoke: "Cancel this licence? CRATOR will refuse it at the next online check. This does not " +
        "delete its history. A PC that stays offline keeps working until it next connects.",
  reveal: "Show the full key on this screen? Anyone looking at your screen can copy it. It will " +
        "be hidden after 10 minutes.",
  replace: "Replace this key? The old key will be cancelled. Its PCs will move to the new key, " +
        "which you must send to the school.",
  convert: "Convert this demo to a full licence with the settings you entered? Demo limits will " +
        "end and the same key and PCs will continue.",
  extend: "Add the days and scans you entered to this demo? Added days count from its original start date.",
  reset: "Reset the move allowance for this licence now? All previous PC moves will stay in the history.",
  deactivate: "Deactivate this PC? It will lose scanning access at its next online check and free " +
        "one PC place. This does not use a customer move. A PC that stays offline keeps working until it next connects.",
  edit: "Save these customer details and licence settings? CRATOR will receive the changes at " +
        "its next online check.",
  allowDemo: "Allow one more demo on this PC? It can then start one more free demo or activate one more demo key. The allowance is used up by that demo.",
  block: "Block this version? Blocked versions are never installed by updates. Copies already " +
        "installed stay on the PC.",
  allow: "Allow this version? Updates may install it if the licence includes that release."
};
export const localErrors = {
  network: "Could not reach the licence server. Check your connection and try again. Your " +
        "entries are still here.",
  copy: "Could not copy automatically. Select the key or message and copy it yourself.",
  response: "The server returned an unexpected response. Try again. Your entries are still here.",
  extend: "Enter at least one extra day or scan before extending the demo."
};
