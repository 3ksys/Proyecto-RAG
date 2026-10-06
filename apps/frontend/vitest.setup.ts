import "@testing-library/jest-dom";

// jsdom does not implement Element.prototype.scrollTo. ChatPanel scrolls its own
// transcript with it; a no-op lets it render, and tests spy on it to see the target.
//
// There is deliberately NO scrollIntoView polyfill: scrollIntoView scrolls every
// scrollable ancestor, which is what moved the page under the chat
// (frontend-app-shell §el-chat-tiene-un-solo-scroller). Without the polyfill a
// reintroduced call throws in every test that renders it. The ONE sanctioned caller
// is `SourcesDrawer`'s `focusGroup` (fragmentos-en-panel-de-fuentes): it scrolls a
// group inside the drawer's portal, `block: "nearest"`, never an ancestor of the
// transcript — the tests that open the drawer from a chip install a spy for it.
if (typeof Element !== "undefined" && !Element.prototype.scrollTo) {
  Element.prototype.scrollTo = () => {};
}
