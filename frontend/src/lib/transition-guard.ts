// A plain module (no "use client"), so the server layout can inline it.

/**
 * Page animations (view transitions) are cancelled by the browser when the window
 * changes size mid-animation, e.g. a resize or a phone rotating. That is harmless:
 * the new page still shows, just without the animation. React already ignores this
 * cancellation, but it matches the browser's exact wording, and newer Chrome words it
 * differently ("Transition was aborted because of invalid state. Viewport size changed"),
 * so it is reported as an uncaught error. This listener runs first and silences that
 * one case only; every other error is still reported.
 */
export const TRANSITION_GUARD_SCRIPT = `addEventListener("error",function(e){var x=e.error;if(x&&x.name==="InvalidStateError"&&/view transition|transition was aborted/i.test(x.message||"")){e.preventDefault();e.stopImmediatePropagation()}})`;
