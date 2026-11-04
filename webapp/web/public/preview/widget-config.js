/* MathJax 2's settings inside an interactive part (JSXGraph, Parsons) of the preview.
   STACK's widget page names MathJax 3 on a public CDN; the server swaps in this file and
   the app's own MathJax 2.7.9 (webapp/server/preview.py, widget_page). Unlike the frame
   (frame-config.js), the page is typeset as it loads. A Parsons widget calls MathJax 3's
   typesetPromise() once its steps are built (then sizes itself): here it is MathJax 2's
   Typeset, wrapped in a promise. */
window.MathJax = {
  AuthorInit: function () {
    MathJax.Hub.Config({
      messageStyle: "none",
      showMathMenu: false,
      tex2jax: { inlineMath: [["\\(", "\\)"]], displayMath: [["\\[", "\\]"]], processEscapes: true },
      CommonHTML: { scale: 100 }
    });
    MathJax.typesetPromise = function (elements) {
      return new Promise(function (resolve) {
        MathJax.Hub.Queue(["Typeset", MathJax.Hub, elements && elements.length ? elements : undefined], resolve);
      });
    };
  }
};
