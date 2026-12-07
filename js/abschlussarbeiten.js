(function () {
    'use strict';

    var INAPP = 'in Bearbeitung';
    var SICHTBARE_JAHRE = 5;

    document.addEventListener('DOMContentLoaded', function () {
        var nav = document.getElementById('abschluss-jahre');
        var liste = document.getElementById('abschluss-liste');
        if (!nav || !liste) { return; }

        fetch('data/abschlussarbeiten.json', { cache: 'no-cache' })
            .then(function (response) {
                if (!response.ok) { throw new Error('HTTP ' + response.status); }
                return response.json();
            })
            .then(function (arbeiten) {
                init(nav, liste, arbeiten);
            })
            .catch(function () {
                // Container bleiben leer, wenn das JSON nicht geladen werden kann
            });
    });

    function init(nav, liste, arbeiten) {
        var currentYear = String(new Date().getFullYear());
        var jahre = [];
        arbeiten.forEach(function (arbeit) {
            if (arbeit.jahr !== INAPP && jahre.indexOf(arbeit.jahr) === -1) {
                jahre.push(arbeit.jahr);
            }
        });
        jahre.sort(function (a, b) { return Number(b) - Number(a); });
        if (!jahre.length) { return; }

        var aktivesJahr = jahre.indexOf(currentYear) !== -1 ? currentYear : jahre[0];
        var aktiverIndex = jahre.indexOf(aktivesJahr);
        var fensterStart = Math.max(0, Math.min(aktiverIndex, jahre.length - SICHTBARE_JAHRE));

        function renderNav() {
            if (aktiverIndex < fensterStart) {
                fensterStart = aktiverIndex;
            } else if (aktiverIndex > fensterStart + SICHTBARE_JAHRE - 1) {
                fensterStart = aktiverIndex - SICHTBARE_JAHRE + 1;
            }
            fensterStart = Math.max(0, Math.min(fensterStart, Math.max(0, jahre.length - SICHTBARE_JAHRE)));

            nav.innerHTML = '';

            if (aktiverIndex > 0) {
                nav.appendChild(pfeil('\u2190', 'Zur\u00fcck', function () {
                    waehle(jahre[aktiverIndex - 1]);
                }));
            }

            jahre.slice(fensterStart, fensterStart + SICHTBARE_JAHRE).forEach(function (jahr) {
                var button = document.createElement('button');
                button.type = 'button';
                button.className = 'jahr-button';
                button.textContent = jahr;
                button.setAttribute('role', 'tab');
                button.setAttribute('aria-selected', jahr === aktivesJahr ? 'true' : 'false');
                if (jahr === aktivesJahr) { button.classList.add('aktiv'); }
                button.addEventListener('click', function () { waehle(jahr); });
                nav.appendChild(button);
            });

            if (aktiverIndex < jahre.length - 1) {
                nav.appendChild(pfeil('\u2192', 'Weiter', function () {
                    waehle(jahre[aktiverIndex + 1]);
                }));
            }
        }

        function pfeil(text, label, onclick) {
            var button = document.createElement('button');
            button.type = 'button';
            button.className = 'jahr-button jahr-pfeil';
            button.textContent = text;
            button.setAttribute('aria-label', label);
            button.setAttribute('title', label);
            button.addEventListener('click', onclick);
            return button;
        }

        function waehle(jahr) {
            aktivesJahr = jahr;
            aktiverIndex = jahre.indexOf(jahr);
            renderNav();
            renderListe(jahr);
        }

        function renderListe(jahr) {
            var eintraege = arbeiten.filter(function (arbeit) {
                return arbeit.jahr === jahr || (jahr === currentYear && arbeit.jahr === INAPP);
            });
            eintraege.sort(function (a, b) {
                return (a.jahr === INAPP ? 0 : 1) - (b.jahr === INAPP ? 0 : 1);
            });

            liste.innerHTML = '';
            eintraege.forEach(function (arbeit) {
                var item = document.createElement('div');
                item.className = 'arbeit';

                var meta = document.createElement('div');
                meta.className = 'arbeit-meta';
                meta.appendChild(span('arbeit-name', arbeit.name));
                meta.appendChild(span('arbeit-jahr', arbeit.jahr));
                meta.appendChild(span('arbeit-typ', arbeit.typ));

                var thema = document.createElement('p');
                thema.className = 'arbeit-thema';
                thema.textContent = arbeit.thema;

                item.appendChild(meta);
                item.appendChild(thema);
                liste.appendChild(item);
            });
        }

        function span(className, text) {
            var element = document.createElement('span');
            element.className = className;
            element.textContent = text;
            return element;
        }

        renderNav();
        renderListe(aktivesJahr);
    }
})();
