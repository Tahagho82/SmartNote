import { Editor, Extension, Node, mergeAttributes } from "@tiptap/core";
import StarterKit from "@tiptap/starter-kit";
import Underline from "@tiptap/extension-underline";
import Link from "@tiptap/extension-link";
import TextAlign from "@tiptap/extension-text-align";
import TextStyle from "@tiptap/extension-text-style";
import Color from "@tiptap/extension-color";
import Highlight from "@tiptap/extension-highlight";
import Table from "@tiptap/extension-table";
import TableRow from "@tiptap/extension-table-row";
import TableCell from "@tiptap/extension-table-cell";
import TableHeader from "@tiptap/extension-table-header";
import CodeBlockLowlight from "@tiptap/extension-code-block-lowlight";
import { common, createLowlight } from "lowlight";
import katex from "katex";

const lowlight = createLowlight(common);

function renderLatexToElement(el, latex, displayMode) {
  el.innerHTML = "";
  const cleaned = (latex || "").trim().replace(/(?<!\\)\\$/, "").trim();
  try {
    katex.render(cleaned, el, {
      displayMode: !!displayMode,
      throwOnError: false,
      strict: false,
      output: "html",
    });
  } catch (err) {
    el.textContent = latex || "";
  }
}

const DirectionExtension = Extension.create({
  name: "direction",
  addGlobalAttributes() {
    return [
      {
        types: ["paragraph", "heading", "blockquote", "listItem", "bulletList", "orderedList", "table"],
        attributes: {
          dir: {
            default: "auto",
            parseHTML: (element) => element.getAttribute("dir") || "auto",
            renderHTML: (attributes) => {
              if (!attributes.dir || attributes.dir === "auto") {
                return { dir: "auto" };
              }
              return { dir: attributes.dir };
            },
          },
        },
      },
    ];
  },
  addCommands() {
    return {
      setTextDirection:
        (dir) =>
        ({ commands }) => {
          const types = ["paragraph", "heading", "blockquote", "listItem", "bulletList", "orderedList", "table"];
          let ok = false;
          for (const t of types) {
            if (commands.updateAttributes(t, { dir })) {
              ok = true;
            }
          }
          return ok;
        },
    };
  },
});

const FontSizeExtension = Extension.create({
  name: "fontSize",
  addGlobalAttributes() {
    return [
      {
        types: ["textStyle"],
        attributes: {
          fontSize: {
            default: null,
            parseHTML: (element) => element.style.fontSize || null,
            renderHTML: (attributes) => {
              if (!attributes.fontSize) return {};
              return { style: `font-size: ${attributes.fontSize}` };
            },
          },
        },
      },
    ];
  },
  addCommands() {
    return {
      setFontSize:
        (fontSize) =>
        ({ chain }) =>
          chain().setMark("textStyle", { fontSize }).run(),
      unsetFontSize:
        () =>
        ({ chain }) =>
          chain().setMark("textStyle", { fontSize: null }).removeEmptyTextStyle().run(),
    };
  },
});

const MathInline = Node.create({
  name: "mathInline",
  group: "inline",
  inline: true,
  atom: true,

  addAttributes() {
    return {
      latex: {
        default: "",
        parseHTML: (el) => el.getAttribute("data-latex") || el.textContent || "",
        renderHTML: (attrs) => ({
          "data-type": "math-inline",
          "data-latex": attrs.latex,
        }),
      },
    };
  },

  parseHTML() {
    return [{ tag: 'span[data-type="math-inline"]' }];
  },

  renderHTML({ HTMLAttributes }) {
    return ["span", mergeAttributes(HTMLAttributes, { class: "sn-math-inline", dir: "ltr" })];
  },

  addNodeView() {
    return ({ node, getPos, editor }) => {
      const dom = document.createElement("span");
      dom.className = "sn-math-inline";
      dom.setAttribute("dir", "ltr");
      dom.setAttribute("data-type", "math-inline");
      dom.setAttribute("data-latex", node.attrs.latex || "");
      dom.title = "Click to edit LaTeX";
      renderLatexToElement(dom, node.attrs.latex, false);

      dom.addEventListener("click", (e) => {
        if (!editor.isEditable) return;
        e.preventDefault();
        e.stopPropagation();
        if (window.snBridge && typeof getPos === "function") {
          window.snBridge.requestEditEquation(getPos(), node.attrs.latex || "", false);
        }
      });

      return {
        dom,
        update(updatedNode) {
          if (updatedNode.type.name !== "mathInline") return false;
          dom.setAttribute("data-latex", updatedNode.attrs.latex || "");
          renderLatexToElement(dom, updatedNode.attrs.latex, false);
          return true;
        },
      };
    };
  },
});

const MathBlock = Node.create({
  name: "mathBlock",
  group: "block",
  atom: true,

  addAttributes() {
    return {
      latex: {
        default: "",
        parseHTML: (el) => el.getAttribute("data-latex") || el.textContent || "",
        renderHTML: (attrs) => ({
          "data-type": "math-block",
          "data-latex": attrs.latex,
        }),
      },
    };
  },

  parseHTML() {
    return [{ tag: 'div[data-type="math-block"]' }];
  },

  renderHTML({ HTMLAttributes }) {
    return ["div", mergeAttributes(HTMLAttributes, { class: "sn-math-block", dir: "ltr" })];
  },

  addNodeView() {
    return ({ node, getPos, editor }) => {
      const dom = document.createElement("div");
      dom.className = "sn-math-block";
      dom.setAttribute("dir", "ltr");
      dom.setAttribute("data-type", "math-block");
      dom.setAttribute("data-latex", node.attrs.latex || "");
      dom.title = "Click to edit LaTeX equation";
      renderLatexToElement(dom, node.attrs.latex, true);

      dom.addEventListener("click", (e) => {
        if (!editor.isEditable) return;
        e.preventDefault();
        e.stopPropagation();
        if (window.snBridge && typeof getPos === "function") {
          window.snBridge.requestEditEquation(getPos(), node.attrs.latex || "", true);
        }
      });

      return {
        dom,
        update(updatedNode) {
          if (updatedNode.type.name !== "mathBlock") return false;
          dom.setAttribute("data-latex", updatedNode.attrs.latex || "");
          renderLatexToElement(dom, updatedNode.attrs.latex, true);
          return true;
        },
      };
    };
  },
});

let mermaidCounter = 0;
function renderMermaidToElement(el, code) {
  el.innerHTML = "";
  const trimmed = (code || "").trim();
  if (!trimmed) {
    el.textContent = "Empty Mermaid diagram";
    return;
  }
  if (typeof window.mermaid === "undefined") {
    el.textContent = trimmed;
    return;
  }
  try {
    const id = `sn-mermaid-${++mermaidCounter}`;
    window.mermaid.render(id, trimmed).then(({ svg }) => {
      el.innerHTML = svg;
    }).catch(() => {
      el.textContent = trimmed;
    });
  } catch (err) {
    el.textContent = trimmed;
  }
}

const MermaidBlock = Node.create({
  name: "mermaidBlock",
  group: "block",
  atom: true,

  addAttributes() {
    return {
      code: {
        default: "flowchart TD\n    A[Start] --> B[End]",
        parseHTML: (el) => el.getAttribute("data-code") || el.textContent || "",
        renderHTML: (attrs) => ({
          "data-type": "mermaid-block",
          "data-code": attrs.code,
        }),
      },
    };
  },

  parseHTML() {
    return [{ tag: 'div[data-type="mermaid-block"]' }];
  },

  renderHTML({ HTMLAttributes }) {
    return ["div", mergeAttributes(HTMLAttributes, { class: "sn-mermaid-block", dir: "ltr" })];
  },

  addNodeView() {
    return ({ node, getPos, editor }) => {
      const dom = document.createElement("div");
      dom.className = "sn-mermaid-block";
      dom.setAttribute("dir", "ltr");
      dom.setAttribute("data-type", "mermaid-block");
      dom.setAttribute("data-code", node.attrs.code || "");
      dom.title = "Click to edit Mermaid diagram";
      renderMermaidToElement(dom, node.attrs.code);

      dom.addEventListener("click", (e) => {
        if (!editor.isEditable) return;
        e.preventDefault();
        e.stopPropagation();
        if (window.snBridge && typeof getPos === "function") {
          window.snBridge.requestEditMermaid(getPos(), node.attrs.code || "");
        }
      });

      return {
        dom,
        update(updatedNode) {
          if (updatedNode.type.name !== "mermaidBlock") return false;
          dom.setAttribute("data-code", updatedNode.attrs.code || "");
          renderMermaidToElement(dom, updatedNode.attrs.code);
          return true;
        },
      };
    };
  },
});

const CalloutBlock = Node.create({
  name: "calloutBlock",
  group: "block",
  content: "block+",
  defining: true,

  addAttributes() {
    return {
      calloutType: {
        default: "exam",
        parseHTML: (el) => el.getAttribute("data-callout-type") || "exam",
        renderHTML: (attrs) => ({
          "data-type": "callout",
          "data-callout-type": attrs.calloutType || "exam",
        }),
      },
    };
  },

  parseHTML() {
    return [{ tag: 'div[data-type="callout"]' }];
  },

  renderHTML({ HTMLAttributes }) {
    const t = HTMLAttributes["data-callout-type"] || "exam";
    return ["div", mergeAttributes(HTMLAttributes, { class: `sn-callout sn-callout-${t}` }), 0];
  },
});

const CodeOutputBlock = Node.create({
  name: "codeOutputBlock",
  group: "block",
  content: "block+",
  defining: true,

  parseHTML() {
    return [{ tag: 'div[data-type="code-output"]' }];
  },

  renderHTML({ HTMLAttributes }) {
    return ["div", mergeAttributes(HTMLAttributes, { "data-type": "code-output", class: "sn-code-output", dir: "ltr" }), 0];
  },

  addNodeView() {
    return ({ node, getPos, editor }) => {
      const wrap = document.createElement("div");
      wrap.className = "sn-code-output";
      wrap.setAttribute("data-type", "code-output");
      wrap.setAttribute("dir", "ltr");

      const bar = document.createElement("div");
      bar.className = "sn-code-output-bar";
      bar.contentEditable = "false";

      const lbl = document.createElement("span");
      lbl.textContent = "▶ Output";

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "sn-cell-del-btn";
      delBtn.textContent = "✕";
      delBtn.title = "Delete output";
      delBtn.onclick = (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (!editor.isEditable || typeof getPos !== "function") return;
        const pos = getPos();
        editor.chain().focus().deleteRange({ from: pos, to: pos + node.nodeSize }).run();
      };

      bar.appendChild(lbl);
      bar.appendChild(delBtn);

      const content = document.createElement("div");
      content.className = "sn-code-output-body";

      wrap.appendChild(bar);
      wrap.appendChild(content);

      return {
        dom: wrap,
        contentDOM: content,
        update(updatedNode) {
          if (updatedNode.type.name !== "codeOutputBlock") return false;
          node = updatedNode;
          return true;
        },
      };
    };
  },
});

const SmartCodeBlock = CodeBlockLowlight.extend({
  addNodeView() {
    return ({ node, getPos, editor }) => {
      const wrap = document.createElement("div");
      wrap.className = "sn-code-card";
      wrap.setAttribute("dir", "ltr");

      const header = document.createElement("div");
      header.className = "sn-code-header";
      header.contentEditable = "false";

      const langBadge = document.createElement("span");
      langBadge.className = "sn-code-lang";
      langBadge.textContent = (node.attrs.language || "code").toUpperCase();

      const actions = document.createElement("div");
      actions.className = "sn-code-actions";

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.textContent = "Copy";
      copyBtn.onclick = (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (navigator.clipboard) {
          navigator.clipboard.writeText(node.textContent || "");
          copyBtn.textContent = "Copied!";
          setTimeout(() => { copyBtn.textContent = "Copy"; }, 1200);
        }
      };

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "sn-cell-del-btn";
      delBtn.textContent = "✕ Delete";
      delBtn.onclick = (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (!editor.isEditable || typeof getPos !== "function") return;
        const pos = getPos();
        editor.chain().focus().deleteRange({ from: pos, to: pos + node.nodeSize }).run();
      };

      actions.appendChild(copyBtn);
      actions.appendChild(delBtn);
      header.appendChild(langBadge);
      header.appendChild(actions);

      const pre = document.createElement("pre");
      const code = document.createElement("code");
      if (node.attrs.language) {
        code.className = `language-${node.attrs.language}`;
      }
      pre.appendChild(code);

      wrap.appendChild(header);
      wrap.appendChild(pre);

      return {
        dom: wrap,
        contentDOM: code,
        update(updatedNode) {
          if (updatedNode.type.name !== "codeBlock") return false;
          node = updatedNode;
          langBadge.textContent = (updatedNode.attrs.language || "code").toUpperCase();
          return true;
        },
      };
    };
  },
});

const SmartImage = Node.create({
  name: "smartImage",
  group: "block",
  draggable: true,
  atom: true,

  addAttributes() {
    return {
      src: { default: "" },
      alt: { default: "" },
      title: { default: "" },
      width: { default: null },
      caption: {
        default: "",
        parseHTML: (el) => el.getAttribute("data-caption") || "",
        renderHTML: (attrs) => (attrs.caption ? { "data-caption": attrs.caption } : {}),
      },
      mediaId: {
        default: "",
        parseHTML: (el) => el.getAttribute("data-media-id") || "",
        renderHTML: (attrs) => (attrs.mediaId ? { "data-media-id": attrs.mediaId } : {}),
      },
      originalSrc: {
        default: "",
        parseHTML: (el) => el.getAttribute("data-original-src") || "",
        renderHTML: (attrs) => (attrs.originalSrc ? { "data-original-src": attrs.originalSrc } : {}),
      },
      status: {
        default: "ready",
        parseHTML: (el) => el.getAttribute("data-status") || "ready",
        renderHTML: (attrs) => ({ "data-status": attrs.status || "ready" }),
      },
    };
  },

  parseHTML() {
    return [
      { tag: "img[src]" },
      {
        tag: "figure",
        getAttrs: (el) => {
          const img = el.querySelector("img");
          if (!img) return false;
          const cap = el.querySelector("figcaption");
          return {
            src: img.getAttribute("src") || "",
            alt: img.getAttribute("alt") || "",
            title: img.getAttribute("title") || "",
            width: img.getAttribute("width") || null,
            caption: cap ? cap.textContent : img.getAttribute("data-caption") || "",
            mediaId: img.getAttribute("data-media-id") || "",
            originalSrc: img.getAttribute("data-original-src") || "",
            status: img.getAttribute("data-status") || "ready",
          };
        },
      },
    ];
  },

  renderHTML({ HTMLAttributes }) {
    const attrs = { ...HTMLAttributes };
    return ["img", mergeAttributes(attrs)];
  },

  addNodeView() {
    return ({ node, getPos, editor }) => {
      const figure = document.createElement("figure");
      figure.className = "sn-image-figure";

      const imgWrap = document.createElement("div");
      imgWrap.className = "sn-image-wrap";

      const img = document.createElement("img");
      const statusBadge = document.createElement("div");
      statusBadge.className = "sn-image-status";

      const captionEl = document.createElement("figcaption");
      captionEl.className = "sn-image-caption";

      const controls = document.createElement("div");
      controls.className = "sn-image-controls";

      const resizeBtn = document.createElement("button");
      resizeBtn.type = "button";
      resizeBtn.textContent = "Resize";
      resizeBtn.onclick = (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (!editor.isEditable || typeof getPos !== "function") return;
        const current = node.attrs.width || "100%";
        const next = current === "100%" ? "75%" : current === "75%" ? "50%" : "100%";
        editor.chain().focus().setNodeSelection(getPos()).updateAttributes("smartImage", { width: next }).run();
      };

      const capBtn = document.createElement("button");
      capBtn.type = "button";
      capBtn.textContent = "Caption";
      capBtn.onclick = (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (!editor.isEditable || typeof getPos !== "function") return;
        if (window.snBridge) {
          window.snBridge.requestEditCaption(getPos(), node.attrs.caption || "");
        }
      };

      controls.appendChild(resizeBtn);
      controls.appendChild(capBtn);

      imgWrap.appendChild(img);
      imgWrap.appendChild(statusBadge);
      imgWrap.appendChild(controls);
      figure.appendChild(imgWrap);
      figure.appendChild(captionEl);

      function sync(n) {
        img.src = n.attrs.src || "";
        img.alt = n.attrs.alt || "";
        img.title = n.attrs.title || "";
        if (n.attrs.width) {
          img.style.width = n.attrs.width;
        } else {
          img.style.width = "";
        }

        const st = n.attrs.status || "ready";
        figure.setAttribute("data-status", st);
        statusBadge.innerHTML = "";
        if (st === "downloading") {
          statusBadge.style.display = "flex";
          statusBadge.textContent = "Downloading image...";
        } else if (st === "failed") {
          statusBadge.style.display = "flex";
          const msg = document.createElement("span");
          msg.textContent = "Image failed to load ";
          const retry = document.createElement("button");
          retry.type = "button";
          retry.textContent = "Retry";
          retry.className = "sn-retry-btn";
          retry.onclick = (e) => {
            e.preventDefault();
            e.stopPropagation();
            if (window.snBridge && n.attrs.mediaId) {
              window.snBridge.retryMediaDownload(n.attrs.mediaId);
            }
          };
          statusBadge.appendChild(msg);
          statusBadge.appendChild(retry);
        } else {
          statusBadge.style.display = "none";
        }

        if (n.attrs.caption) {
          captionEl.style.display = "block";
          captionEl.textContent = n.attrs.caption;
        } else {
          captionEl.style.display = "none";
          captionEl.textContent = "";
        }
      }

      sync(node);

      return {
        dom: figure,
        update(updatedNode) {
          if (updatedNode.type.name !== "smartImage") return false;
          node = updatedNode;
          sync(updatedNode);
          return true;
        },
      };
    };
  },
});

let editorInstance = null;
let suppressChange = false;

function initSmartNoteEditor() {
  if (typeof window.mermaid !== "undefined") {
    window.mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "default" });
  }
  const mount = document.getElementById("editor");
  editorInstance = new Editor({
    element: mount,
    extensions: [
      StarterKit.configure({
        codeBlock: false,
      }),
      SmartCodeBlock.configure({
        lowlight,
      }),
      Underline,
      Link.configure({
        openOnClick: false,
        autolink: true,
        HTMLAttributes: {
          rel: "noopener noreferrer",
        },
      }),
      TextAlign.configure({
        types: ["heading", "paragraph"],
      }),
      TextStyle,
      Color,
      Highlight.configure({ multicolor: true }),
      FontSizeExtension,
      DirectionExtension,
      Table.configure({
        resizable: true,
      }),
      TableRow,
      TableHeader,
      TableCell,
      MathInline,
      MathBlock,
      MermaidBlock,
      CalloutBlock,
      CodeOutputBlock,
      SmartImage,
    ],
    content: "<p></p>",
    editorProps: {
      handlePaste(view, event) {
        // Intercept paste and delegate to Python Smart Paste
        if (window.snBridge) {
          event.preventDefault();
          window.snBridge.handleSmartPaste();
          return true;
        }
        return false;
      },
    },
    onUpdate({ editor }) {
      if (suppressChange) return;
      if (window.snBridge) {
        window.snBridge.onContentChanged(editor.getHTML());
      }
    },
  });

  window.SmartNoteEditor = {
    setContent(html) {
      suppressChange = true;
      editorInstance.commands.setContent(html || "<p></p>", false);
      suppressChange = false;
    },
    insertContent(html) {
      editorInstance.chain().focus().insertContent(html).run();
    },
    getHTML() {
      return editorInstance.getHTML();
    },
    getJSON() {
      return JSON.stringify(editorInstance.getJSON());
    },
    setEditable(editable) {
      editorInstance.setEditable(!!editable);
      document.body.classList.toggle("preview-mode", !editable);
    },
    setTheme(theme) {
      document.documentElement.setAttribute("data-theme", theme === "dark" ? "dark" : "light");
    },
    setDefaultDirection(dir) {
      document.getElementById("editor").setAttribute("dir", dir || "auto");
    },
    undo() {
      editorInstance.chain().focus().undo().run();
    },
    redo() {
      editorInstance.chain().focus().redo().run();
    },
    toggleBold() {
      editorInstance.chain().focus().toggleBold().run();
    },
    toggleItalic() {
      editorInstance.chain().focus().toggleItalic().run();
    },
    toggleUnderline() {
      editorInstance.chain().focus().toggleUnderline().run();
    },
    toggleStrike() {
      editorInstance.chain().focus().toggleStrike().run();
    },
    toggleCode() {
      editorInstance.chain().focus().toggleCode().run();
    },
    toggleCodeBlock() {
      editorInstance.chain().focus().toggleCodeBlock().run();
    },
    toggleBlockquote() {
      editorInstance.chain().focus().toggleBlockquote().run();
    },
    toggleBulletList() {
      editorInstance.chain().focus().toggleBulletList().run();
    },
    toggleOrderedList() {
      editorInstance.chain().focus().toggleOrderedList().run();
    },
    setHeading(level) {
      if (level === 0) {
        editorInstance.chain().focus().setParagraph().run();
      } else {
        editorInstance.chain().focus().toggleHeading({ level }).run();
      }
    },
    setAlign(align) {
      editorInstance.chain().focus().setTextAlign(align).run();
    },
    setDirection(dir) {
      editorInstance.chain().focus().setTextDirection(dir).run();
    },
    setFontSize(size) {
      if (!size) {
        editorInstance.chain().focus().unsetFontSize().run();
      } else {
        editorInstance.chain().focus().setFontSize(size).run();
      }
    },
    setColor(color) {
      editorInstance.chain().focus().setColor(color).run();
    },
    setHighlight(color) {
      editorInstance.chain().focus().toggleHighlight({ color }).run();
    },
    insertTable(rows = 3, cols = 3) {
      editorInstance.chain().focus().insertTable({ rows, cols, withHeaderRow: true }).run();
    },
    setLink(href) {
      if (!href) {
        editorInstance.chain().focus().unsetLink().run();
      } else {
        editorInstance.chain().focus().extendMarkRange("link").setLink({ href }).run();
      }
    },
    insertMath(latex, isBlock) {
      if (isBlock) {
        editorInstance.chain().focus().insertContent({ type: "mathBlock", attrs: { latex } }).run();
      } else {
        editorInstance.chain().focus().insertContent({ type: "mathInline", attrs: { latex } }).run();
      }
    },
    updateMathAt(pos, latex, isBlock) {
      const nodeType = isBlock ? "mathBlock" : "mathInline";
      editorInstance.chain().focus().setNodeSelection(pos).updateAttributes(nodeType, { latex }).run();
    },
    insertMermaid(code) {
      editorInstance.chain().focus().insertContent({ type: "mermaidBlock", attrs: { code } }).run();
    },
    updateMermaidAt(pos, code) {
      editorInstance.chain().focus().setNodeSelection(pos).updateAttributes("mermaidBlock", { code }).run();
    },
    insertCallout(calloutType = "exam") {
      editorInstance
        .chain()
        .focus()
        .insertContent({
          type: "calloutBlock",
          attrs: { calloutType },
          content: [{ type: "paragraph" }],
        })
        .run();
    },
    updateCaptionAt(pos, caption) {
      editorInstance.chain().focus().setNodeSelection(pos).updateAttributes("smartImage", { caption }).run();
    },
    insertImage(attrs) {
      editorInstance.chain().focus().insertContent({ type: "smartImage", attrs }).run();
    },
    updateMediaStatus(mediaId, status, newSrc) {
      const { state, dispatch } = editorInstance.view;
      let tr = state.tr;
      let modified = false;
      state.doc.descendants((node, pos) => {
        if (node.type.name === "smartImage" && node.attrs.mediaId === mediaId) {
          const nextAttrs = { ...node.attrs, status };
          if (newSrc) nextAttrs.src = newSrc;
          tr = tr.setNodeMarkup(pos, undefined, nextAttrs);
          modified = true;
        }
      });
      if (modified) {
        dispatch(tr);
      }
    },
    scrollToHeading(index) {
      const headings = document.querySelectorAll("#editor h1, #editor h2, #editor h3");
      if (headings && headings[index]) {
        headings[index].scrollIntoView({ behavior: "smooth", block: "start" });
      }
    },
  };

  window.__snEditorInitialized = true;
  if (window.snBridge && window.snBridge.onEditorReady) {
    window.snBridge.onEditorReady();
  }
}

document.addEventListener("DOMContentLoaded", initSmartNoteEditor);
