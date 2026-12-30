/* A drawing of the question whose code stops: the teacher is told here, where an empty frame would be.
   Only in this preview (webapp/server/preview.py, widget_page); in Moodle the student sees the empty frame. */
(function () {
  var said = false;
  function say(what) {
    if (said) return;
    said = true;
    var show = function () {
      var note = document.createElement("p");
      note.setAttribute("role", "alert");
      note.style.cssText = "position:absolute;z-index:99;left:0;right:0;top:0;margin:0;padding:8px 10px;font:14px/1.4 sans-serif;color:#7a1f12;background:#fdecea;border:1px solid #e0a59c";
      note.textContent = "This drawing doesn't work: its code stops at “" + String(what || "an error").replace(/^Uncaught\s*/, "").slice(0, 200) + "”. Students would see it empty or broken.";
      document.body.appendChild(note);
    };
    if (document.body) show(); else document.addEventListener("DOMContentLoaded", show);
  }
  window.addEventListener("error", function (e) { if (e.message) say(e.message); });
  window.addEventListener("unhandledrejection", function (e) { say((e.reason && e.reason.message) || e.reason); });
})();
