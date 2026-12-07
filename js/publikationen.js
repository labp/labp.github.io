(function () {
    'use strict';

    var SICHTBARE_JAHRE = 5;

    document.addEventListener('DOMContentLoaded', function () {
        var nav = document.getElementById('publikationen-jahre');
        var liste = document.getElementById('publikationen-liste');
        if (!nav || !liste) { return; }

        fetch('data/publikationen.json', { cache: 'no-cache' })
            .then(function (response) {
                if (!response.ok) { throw new Error('HTTP ' + response.status); }
                return response.json();
            })
            .then(function (publikationen) {
                init(nav, liste, publikationen);
            })
            .catch(function () {
                // Container bleiben leer, wenn das JSON nicht geladen werden kann
            });
    });

    function init(nav, liste, publikationen) {
        var currentYear = String(new Date().getFullYear());
        var jahre = [];
        publikationen.forEach(function (publikation) {
            if (jahre.indexOf(publikation.jahr) === -1) {
                jahre.push(publikation.jahr);
            }
        });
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
            var eintraege = publikationen.filter(function (publikation) {
                return publikation.jahr === jahr;
            });

            liste.innerHTML = '';
            eintraege.forEach(function (publikation) {
                var item = document.createElement('div');
                item.className = 'publikation';

                var text = document.createElement('p');
                text.className = 'publikation-text';

                if (publikation.autoren) {
                    text.appendChild(span('publikation-autoren', publikation.autoren));
                    text.appendChild(document.createTextNode(' '));
                }

                text.appendChild(span('publikation-jahr', '(' + publikation.jahr + ').'));
                text.appendChild(document.createTextNode(' '));

                text.appendChild(span('publikation-titel', mitPunkt(publikation.titel)));

                if (publikation.quelle) {
                    text.appendChild(document.createTextNode(' '));
                    var quelle = span('publikation-quelle', '');
                    if (publikation.url) {
                        var link = document.createElement('a');
                        link.href = publikation.url;
                        link.target = '_blank';
                        link.rel = 'noopener';
                        link.textContent = mitPunkt(publikation.quelle);
                        quelle.appendChild(link);
                    } else {
                        quelle.textContent = mitPunkt(publikation.quelle);
                    }
                    text.appendChild(quelle);
                }

                item.appendChild(text);
                liste.appendChild(item);
            });
        }

        function mitPunkt(wert) {
            return /[.?!]$/.test(wert) ? wert : wert + '.';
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
