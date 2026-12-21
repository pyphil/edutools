"""Die sechs Kompetenzbereiche des Medienkompetenzrahmens NRW mit ihren Teilkompetenzen."""

# number, title, colour, {Kompetenzkarte.kategorie: (title, description)}
COMPETENCE_AREAS = [
    (1, 'Bedienen und Anwenden', '#009640', {
        '11': (
            '1.1 Medienausstattung (Hardware)',
            'Medienausstattung (Hardware) kennen, auswählen und reflektiert anwenden; mit dieser verantwortungsvoll umgehen',
        ),
        '12': (
            '1.2 Digitale Werkzeuge',
            'Verschiedene digitale Werkzeuge und deren Funktionsumfang kennen, auswählen sowie diese kreativ, reflektiert und zielgerichtet einsetzen',
        ),
        '13': (
            '1.3 Datenorganisation',
            'Informationen und Daten sicher speichern, wiederfinden und von verschiedenen Orten abrufen; Informationen und Daten zusammenfassen, organisieren und strukturiert aufbewahren',
        ),
        '14': (
            '1.4 Datenschutz und Informationssicherheit',
            'Verantwortungsvoll mit persönlichen und fremden Daten umgehen; Datenschutz, Privatsphäre und Informationssicherheit beachten',
        ),
    }),
    (2, 'Informieren und Recherchieren', '#009fe3', {
        '21': (
            '2.1 Informationsrecherche',
            'Informationsrecherchen zielgerichtet durchführen und dabei Suchstrategien anwenden',
        ),
        '22': (
            '2.2 Informationsauswertung',
            'Themenrelevante Informationen und Daten aus Medienangeboten filtern, strukturieren, umwandeln und aufbereiten',
        ),
        '23': (
            '2.3 Informationsbewertung',
            'Informationen, Daten und ihre Quellen sowie dahinterliegende Strategien und Absichten erkennen und kritisch bewerten',
        ),
        '24': (
            '2.4 Informationskritik',
            'Unangemessene und gefährdende Medieninhalte erkennen und hinsichtlich rechtlicher Grundlagen sowie gesellschaftlicher Normen und Werte einschätzen; Jugend und Verbraucherschutz kennen und Hilfs- und Unterstützungsstrukturen nutzen',
        ),
    }),
    (3, 'Kommunizieren und Kooperieren', '#19499d', {
        '31': (
            '3.1 Kommunikations- und Kooperationsprozesse',
            'Kommunikations- und Kooperationsprozesse mit digitalen Werkzeugen zielgerichtet gestalten sowie mediale Produkte und Informationen teilen',
        ),
        '32': (
            '3.2 Kommunikations- und Kooperationsregeln',
            'Regeln für digitale Kommunikation und Kooperation kennen, formulieren und einhalten',
        ),
        '33': (
            '3.3 Kommunikation und Kooperation in der Gesellschaft',
            'Kommunikations- und Kooperationsprozesse im Sinne einer aktiven Teilhabe an der Gesellschaft gestalten und reflektieren; ethische Grundsätze sowie kulturell-gesellschaftliche Normen beachten',
        ),
        '34': (
            '3.4 Cybergewalt und -kriminalität',
            'Persönliche, gesellschaftliche und wirtschaftliche Risiken und Auswirkungen von Cybergewalt und -kriminalität erkennen sowie Ansprechpartner und Reaktionsmöglichkeiten kennen und nutzen',
        ),
    }),
    (4, 'Produzieren und Präsentieren', '#ff00b3', {
        '41': (
            '4.1 Medienproduktion und Präsentation',
            'Medienprodukte adressatengerecht planen, gestalten und präsentieren; Möglichkeiten des Veröffentlichens und Teilens kennen und nutzen',
        ),
        '42': (
            '4.2 Gestaltungsmittel',
            'Gestaltungsmittel von Medienprodukten kennen, reflektiert anwenden sowie hinsichtlich ihrer Qualität, Wirkung und Aussageabsicht beurteilen',
        ),
        '43': (
            '4.3 Quellendokumentation',
            'Standards der Quellenangaben beim Produzieren und Präsentieren von eigenen und fremden Inhalten kennen und anwenden',
        ),
        '44': (
            '4.4 Rechtliche Grundlagen',
            'Rechtliche Grundlagen des Persönlichkeits- (u.a. des Bildrechts), Urheber- und Nutzungsrechts (u.a. Lizenzen) überprüfen, bewerten und beachten',
        ),
    }),
    (5, 'Analysieren und Reflektieren', '#ff0000', {
        '51': (
            '5.1 Medienanalyse',
            'Die Vielfalt der Medien, ihre Entwicklung und Bedeutungen kennen, analysieren und reflektieren',
        ),
        '52': (
            '5.2 Meinungsbildung',
            'Die interessengeleitete Setzung und Verbreitung von Themen in Medien erkennen sowie in Bezug auf die Meinungsbildung beurteilen',
        ),
        '53': (
            '5.3 Identitätsbildung',
            'Chancen und Herausforderungen von Medien für die Realitätswahrnehmung erkennen und analysieren sowie für die eigene Identitätsbildung nutzen',
        ),
        '54': (
            '5.4 Selbstregulierte Mediennutzung',
            'Medien und ihre Wirkungen beschreiben, kritisch reflektieren und deren Nutzung selbstverantwortlich regulieren; andere bei ihrer Mediennutzung unterstützen',
        ),
    }),
    (6, 'Problemlösen und Modellieren', '#fab72c', {
        '61': (
            '6.1 Prinzipien der digitalen Welt',
            'Grundlegende Prinzipien und Funktionsweisen der digitalen Welt identifizieren, kennen, verstehen und bewusst nutzen',
        ),
        '62': (
            '6.2 Algorithmen erkennen',
            'Algorithmische Muster und Strukturen in verschiedenen Kontexten erkennen, nachvollziehen und reflektieren',
        ),
        '63': (
            '6.3 Modellieren und Programmieren',
            'Probleme formalisiert beschreiben, Problemlösestrategien entwickeln und dazu eine strukturierte, algorithmische Sequenz planen; diese auch durch Programmieren umsetzen und die gefundene Lösungsstrategie beurteilen',
        ),
        '64': (
            '6.4 Bedeutung von Algorithmen',
            'Einflüsse von Algorithmen und Auswirkung der Automatisierung von Prozessen in der digitalen Welt beschreiben und reflektieren',
        ),
    }),
]


def build_columns(cards, open_all=False, open_matches=False):
    """
    Group the cards into one column per competence area.

    open_all expands every category that has cards, open_matches only does so because a
    filter is active.
    """
    by_category = {}
    for card in cards:
        by_category.setdefault(card.kategorie, []).append(card)

    columns = []
    for number, title, color, categories in COMPETENCE_AREAS:
        columns.append({
            'number': number,
            'title': title,
            'color': color,
            'categories': [
                {
                    'key': key,
                    'title': category_title,
                    'description': description,
                    'cards': by_category.get(key, []),
                    'open': bool(by_category.get(key)) and (open_all or open_matches),
                }
                for key, (category_title, description) in categories.items()
            ],
        })
    return columns
