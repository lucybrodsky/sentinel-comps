// blocks.js
// Splits a web page into BLOCKS of visible text, the way a reader sees it:
// each paragraph, post, headline or menu item is its own block.
//
// Why: v0.3 read the page as one long string, so the words of a short post
// were mixed in with every menu and button around it and the post was
// missed. Splitting the page first lets each piece of writing be judged on
// its own words.
//
// Loaded by content.js inside web pages, and by the tests (which run it in
// a real browser on generated pages).
//
// A block is marked "chrome" (page furniture, not writing) when it is
//   - inside a <nav>, <button>, menu or toolbar,
//   - a list of links (three or more links making up most of its text),
//   - a string of labels with almost no ordinary sentence words in it
//     ("Home Popular Explore Sign in Create post ..."), or
//   - a short label (under 8 words, not a heading, no sentence punctuation),
//     such as "Posted by someone 3 hours ago".
// Chrome is still checked against the keyword list, but it is never scored
// by the model, and it marks the boundary between one post and the next.
//
// Each block: { t: text, c: true if "chrome" (menu / button / label),
//               s: true if a new post or article starts here }
// Returns { blocks: [...], els: [the page element of each block] }.

(function (root) {
  // Elements that sit inside a line of text. Everything else starts a new block.
  const INLINE = new Set(["A", "ABBR", "B", "BDI", "BDO", "BIG", "BR", "CITE", "CODE", "DATA", "DEL", "DFN", "EM", "FONT",
    "I", "IMG", "INS", "KBD", "LABEL", "MARK", "Q", "S", "SAMP", "SMALL", "SPAN", "STRIKE", "STRONG", "SUB", "SUP",
    "TIME", "TT", "U", "VAR", "WBR"]);
  // Never read.
  const SKIP = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE", "TEXTAREA", "INPUT", "SELECT", "OPTION", "SVG", "CANVAS",
    "IFRAME", "VIDEO", "AUDIO", "OBJECT", "EMBED", "HEAD", "TITLE", "META", "LINK"]);
  // Page furniture: its text is kept for the keyword check but never scored by the model.
  const CHROME_TAGS = new Set(["NAV", "BUTTON", "MENU"]);
  const CHROME_ROLES = new Set(["navigation", "menu", "menubar", "menuitem", "toolbar", "tablist", "tab", "button", "search"]);
  // A new one of these means a new post / article / comment has started.
  const ITEM_TAGS = new Set(["ARTICLE", "SHREDDIT-POST", "SHREDDIT-COMMENT", "HR"]);
  const ITEM_ROLES = new Set(["article", "listitem", "comment"]);

  const HEADINGS = new Set(["H1", "H2", "H3", "H4", "H5", "H6"]);
  // Ordinary sentence words. Real writing is full of them; menus are not.
  const FUNCTION_WORDS = new Set(("the a an i you he she it we they me my your his her our their is are was were be been am " +
    "to of and that this but not so have has had do does did can will would if as from or just what when how " +
    "there about with at on because very really it's i'm don't can't im dont cant").split(" "));
  const SENTENCE_END = /[.!?\u2026]["')\]]*$/;

  const MAX_BLOCKS = 20000;
  const WORD = /[a-z']+/gi;
  const countWords = (t) => (t.match(WORD) || []).length;

  function isHidden(el) {
    if (el.hidden || el.getAttribute("aria-hidden") === "true") return true;
    if (typeof el.checkVisibility === "function") {
      try { return !el.checkVisibility({ checkVisibilityCSS: true, visibilityProperty: true }); } catch (e) { /* fall through */ }
    }
    return false;
  }

  function extractBlocks(startEl) {
    const blocks = [], els = [];
    let itemSeq = 0;           // which post/article we are inside (0 = none)
    let lastItem = 0;          // the item of the previous prose block
    let open = null;           // the block currently being collected

    function flush() {
      if (!open) return;
      const text = open.parts.join("").replace(/\s+/g, " ").trim();
      const b = open; open = null;
      if (!text) return;
      const words = countWords(text);
      const linkShare = text.length ? b.linkChars / text.length : 0;
      let chrome = b.chrome || words < 3 || (linkShare >= 0.6 && (b.links >= 3 || words < 8));
      if (!chrome && words < 8) chrome = !HEADINGS.has(b.tag) && !SENTENCE_END.test(text);
      if (!chrome && words >= 8) {
        const w = text.toLowerCase().match(WORD) || [];
        let fn = 0;
        for (const x of w) if (FUNCTION_WORDS.has(x)) fn++;
        chrome = fn / w.length < 0.12 && !/[.!?]\s/.test(text);
      }
      const blk = { t: text.slice(0, 6000), c: chrome };
      if (!chrome) {
        if (b.item !== lastItem && blocks.length) blk.s = true;
        lastItem = b.item;
      }
      blocks.push(blk); els.push(b.el);
    }

    function walk(node, owner, inLink, inChrome, item) {
      for (let child = node.firstChild; child; child = child.nextSibling) {
        if (blocks.length >= MAX_BLOCKS) return;
        if (child.nodeType === 3) {                        // text
          const v = child.nodeValue;
          if (!v || !v.trim()) { if (open && v) open.parts.push(" "); continue; }
          if (!open) open = { el: owner, tag: owner.tagName ? owner.tagName.toUpperCase() : "", parts: [], linkChars: 0, links: 0,
                              lastLink: null, chrome: inChrome, item: item };
          open.parts.push(v);
          if (inLink) {
            open.linkChars += v.trim().length;
            if (open.lastLink !== inLink) { open.links++; open.lastLink = inLink; }
          }
          continue;
        }
        if (child.nodeType !== 1) continue;
        const tag = child.tagName.toUpperCase();
        if (SKIP.has(tag) || child.hasAttribute("data-sentinel-indicator")) continue;
        const role = (child.getAttribute("role") || "").toLowerCase();
        const link = inLink || ((tag === "A" || tag === "BUTTON" || role === "button" || role === "link") ? child : null);
        const chrome = inChrome || CHROME_TAGS.has(tag) || CHROME_ROLES.has(role);
        if (INLINE.has(tag)) {
          if (tag === "BR") { if (open) open.parts.push(" "); continue; }
          if (child.hidden || child.getAttribute("aria-hidden") === "true") continue;
          if (open) open.parts.push(" ");
          walk(child, owner, link, chrome, item);
          continue;
        }
        if (isHidden(child)) continue;
        flush();                                            // a block-level element ends the block before it
        let myItem = item;
        if (ITEM_TAGS.has(tag) || ITEM_ROLES.has(role)) myItem = ++itemSeq;
        if (tag === "HR") continue;
        walk(child, child, link, chrome, myItem);
        if (child.shadowRoot) walk(child.shadowRoot, child, link, chrome, myItem);
        flush();
        if (myItem !== item) itemSeq++;                     // leaving a post: whatever follows is a different item
      }
    }

    if (startEl) { walk(startEl, startEl, null, false, 0); flush(); }
    return { blocks, els };
  }

  root.sentinelExtractBlocks = extractBlocks;
  if (typeof module !== "undefined" && module.exports) module.exports = { extractBlocks };
})(typeof self !== "undefined" ? self : this);
