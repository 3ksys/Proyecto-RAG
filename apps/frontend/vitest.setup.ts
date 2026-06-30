import "@testing-library/jest-dom";

// jsdom does not implement Element.prototype.scrollIntoView. Components that call
// it inside effects (e.g. ChatPanel auto-scroll) throw "is not a function" in tests.
// Provide a no-op so those components render under jsdom.
if (typeof Element !== "undefined" && !Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = () => {};
}
