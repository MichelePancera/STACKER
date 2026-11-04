/* MathJax 2's settings for the preview (a file, not an inline script, so the frame's
   content-security policy can allow this app's scripts only). AuthorInit runs as soon as
   MathJax.js has loaded, before it configures itself: the same moment an inline
   text/x-mathjax-config block would. */
window.MathJax = {
  AuthorInit: function () {
    MathJax.Hub.Config({
      skipStartupTypeset: true,
      messageStyle: "none",
      showMathMenu: false,
      tex2jax: { inlineMath: [["\\(", "\\)"]], displayMath: [["\\[", "\\]"]], processEscapes: true },
      CommonHTML: { scale: 100 }
    });
  }
};
