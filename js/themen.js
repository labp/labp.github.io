(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', function () {
        var container = document.getElementById('themen-kacheln');
        if (!container) { return; }

        fetch('data/themen.json', { cache: 'no-cache' })
            .then(function (response) {
                if (!response.ok) { throw new Error('HTTP ' + response.status); }
                return response.json();
            })
            .then(function (themenfelder) {
                renderKacheln(container, themenfelder);
            })
            .catch(function () {
                // Container bleibt leer, wenn das JSON nicht geladen werden kann
            });
    });

    function renderKacheln(container, themenfelder) {
        container.innerHTML = '';
        themenfelder.forEach(function (feld) {
            var unterthemen = Array.isArray(feld.unterthemen) ? feld.unterthemen : [];
            var spalten = [2, 3, 4, 6].indexOf(feld.spalten) !== -1 ? feld.spalten : 2;

            var kachel = document.createElement('div');
            kachel.className = 'themen-kachel themen-kachel--spalten-' + spalten;

            var titel = document.createElement('h3');
            titel.textContent = feld.titel;
            kachel.appendChild(titel);

            var liste = document.createElement('ul');
            unterthemen.forEach(function (thema) {
                var eintrag = document.createElement('li');
                eintrag.textContent = thema;
                liste.appendChild(eintrag);
            });
            kachel.appendChild(liste);

            container.appendChild(kachel);
        });
    }
})();
