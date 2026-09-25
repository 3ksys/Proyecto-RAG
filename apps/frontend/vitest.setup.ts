import "@testing-library/jest-dom";

// jsdom does not implement Element.prototype.scrollTo. ChatPanel scrolls its own
// transcript with it; a no-op lets it render, and tests spy on it to see the target.
//
// There is deliberately NO scrollIntoView polyfill: nothing in the tree calls it
// (grep, own code and the Radix packages in use), and it must stay that way —
// scrollIntoView scrolls every scrollable ancestor, which is what moved the page
// under the chat (frontend-app-shell §el-chat-tiene-un-solo-scroller). Without
// the polyfill a reintroduced call throws in every test that renders it.
if (typeof Element !== "undefined" && !Element.prototype.scrollTo) {
  Element.prototype.scrollTo = () => {};
}
