(function () {
    var toggle = document.getElementById('sidebar-toggle');
    var sidebar = document.getElementById('admin-sidebar');
    if (toggle && sidebar) {
        toggle.addEventListener('click', function () {
            sidebar.classList.toggle('open');
        });
    }

    var forms = document.querySelectorAll('form[data-confirm]');
    forms.forEach(function (form) {
        form.addEventListener('submit', function (e) {
            var msg = form.getAttribute('data-confirm') || 'Yakin ingin melanjutkan?';
            if (!window.confirm(msg)) {
                e.preventDefault();
            }
        });
    });
})();
