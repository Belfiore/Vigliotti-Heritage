/* Story pages: tabs, gentle reveal and the census and manifest switchers.
   Everything on the page is readable without this script. */
(function () {
    document.documentElement.classList.add('js');

    // Tabs: [data-tabs] holds buttons with aria-controls pointing at panels.
    document.querySelectorAll('[data-tabs]').forEach(function (box) {
        var buttons = Array.prototype.slice.call(box.querySelectorAll('[role="tab"]'));
        function select(btn, focus) {
            buttons.forEach(function (b) {
                var on = b === btn;
                b.setAttribute('aria-selected', on ? 'true' : 'false');
                b.tabIndex = on ? 0 : -1;
                var p = document.getElementById(b.getAttribute('aria-controls'));
                if (p) p.hidden = !on;
            });
            if (focus) btn.focus();
            var hl = box.getAttribute('data-highlight');
            if (hl) {
                document.querySelectorAll(hl).forEach(function (el) {
                    el.classList.toggle('on', el.getAttribute('data-for') === btn.getAttribute('aria-controls'));
                });
            }
        }
        buttons.forEach(function (b, i) {
            b.addEventListener('click', function () { select(b, false); });
            b.addEventListener('keydown', function (e) {
                var j = null;
                if (e.key === 'ArrowRight' || e.key === 'ArrowDown') j = (i + 1) % buttons.length;
                if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') j = (i - 1 + buttons.length) % buttons.length;
                if (e.key === 'Home') j = 0;
                if (e.key === 'End') j = buttons.length - 1;
                if (j !== null) { e.preventDefault(); select(buttons[j], true); }
            });
        });
        var start = buttons.filter(function (b) { return b.getAttribute('data-default') === 'true'; })[0] || buttons[0];
        if (start) select(start, false);
    });

    // Reveal blocks as they come into view (skipped when the reader prefers less motion).
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var items = document.querySelectorAll('.reveal');
    if (reduce || !('IntersectionObserver' in window)) {
        items.forEach(function (el) { el.classList.add('in'); });
        return;
    }
    var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
            if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); }
        });
    }, { rootMargin: '0px 0px -8% 0px' });
    items.forEach(function (el) { io.observe(el); });
})();
