/*
 * The public site's few scripts. Every page works without them; they only
 * make three things smoother:
 *
 *   1. Copy buttons ("Copy citation", "Copy link"): shown only when the
 *      browser can copy, since without a script they could do nothing.
 *   2. The Topics menu and the phone menu (<details> elements) close on a
 *      click elsewhere or the Escape key, and only one is open at a time.
 *   3. The list filters are sent as soon as a choice changes, so the
 *      "Show" button is hidden.
 */
(function () {
  "use strict";

  // 1. Copy buttons: <button data-copy="text" data-done="Copied" hidden>.
  function setUpCopyButtons() {
    if (!navigator.clipboard || !window.isSecureContext) {
      return; // The browser cannot copy here: the buttons stay hidden.
    }
    document.querySelectorAll("button[data-copy]").forEach(function (button) {
      var label = button.textContent;
      button.hidden = false;
      button.addEventListener("click", function () {
        navigator.clipboard.writeText(button.getAttribute("data-copy")).then(function () {
          // Say it worked for two seconds, then put the label back.
          button.textContent = button.getAttribute("data-done") || label;
          window.setTimeout(function () {
            button.textContent = label;
          }, 2000);
        });
      });
    });
  }

  // 2. Menus that close by themselves: <details data-closes>.
  function setUpMenus() {
    var menus = Array.prototype.slice.call(document.querySelectorAll("details[data-closes]"));
    function closeAll(except) {
      menus.forEach(function (menu) {
        if (menu !== except) {
          menu.open = false;
        }
      });
    }
    menus.forEach(function (menu) {
      menu.addEventListener("toggle", function () {
        if (menu.open) {
          closeAll(menu);
        }
      });
    });
    document.addEventListener("click", function (event) {
      menus.forEach(function (menu) {
        if (menu.open && !menu.contains(event.target)) {
          menu.open = false;
        }
      });
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        var open = menus.filter(function (menu) {
          return menu.open;
        });
        closeAll(null);
        // Give the keyboard focus back to the menu's own button.
        if (open.length) {
          open[0].querySelector("summary").focus();
        }
      }
    });
  }

  // 3. Filters sent on change: <form data-autosubmit> with <button data-autosubmit-button>.
  function setUpFilters() {
    document.querySelectorAll("form[data-autosubmit]").forEach(function (form) {
      form.querySelectorAll("[data-autosubmit-button]").forEach(function (button) {
        button.hidden = true;
      });
      form.querySelectorAll("select").forEach(function (select) {
        select.addEventListener("change", function () {
          form.submit();
        });
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    setUpCopyButtons();
    setUpMenus();
    setUpFilters();
  });
})();
