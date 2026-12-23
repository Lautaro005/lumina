# ruff: noqa: E501  (the example texts read better on one line)
"""The made-up meetings, sources and chats of scripts/demo.py, in English and Spanish."""

EN = {
    "budget": {
        "title": "Weekly review",
        "tags": ["team", "pricing"],
        "cues": "Q3 budget, cut?\npricing page date\nannual plan?\nsupport hires",
        "enhanced": [
            ("Q3 budget, cut?", "Julián proposes a **10% cut to marketing** to fund two support hires. Marta wants to see the impact on leads before Friday."),
            ("pricing page date", "The new pricing page goes live on **November 5**. Marta Gómez owns it, and the Team plan stays at USD 29 per seat."),
            ("annual plan?", "Whether to offer a discounted annual plan is **still open**. It comes back next week."),
            ("support hires", "Two people, both part time at first. **Ana writes the job post**."),
        ],
        "auto": [("Churn", "Ana reports that most cancellations come in the **first month**, before the second invoice.")],
        "summary": {
            "overview": "The team agreed to publish the new pricing page on November 5 and to look at a 10% cut in marketing to pay for two support hires. The annual plan stays open.",
            "decisions": ["The pricing page goes live on November 5", "The Team plan stays at USD 29 per seat"],
            "action_items": ["Marta: impact of the cut on leads, before Friday", "Ana: job post for support"],
            "open_questions": ["Do we offer an annual plan with a discount?"],
            "topics": ["Budget", "Pricing", "Support"],
        },
        "segments": [
            ("others", "Let's start with the budget. I think we can cut marketing by ten percent and hire two people for support."),
            ("you", "What happens to leads if we do that?"),
            ("others", "Marta, can you look at the impact before Friday?"),
            ("others", "Yes. And the new pricing page is ready, it can go live on November fifth."),
            ("you", "Does the Team plan change?"),
            ("others", "No, it stays at twenty-nine dollars per seat."),
            ("others", "Do we need an annual plan with a discount?"),
            ("you", "Let's leave that one open and talk about it next week."),
        ],
        "assists": [("Who owns the pricing page?", "Marta Gómez owns it, and it goes live on November 5 [1].", [{"title": "Pricing plan", "kind": "note"}])],
    },
    "class": {
        "title": "Constitutional law, unit 4: judicial review",
        "tags": ["class"],
        "cues": "marbury v madison\ndiffuse vs concentrated\nwho can ask",
        "enhanced": [
            ("marbury v madison", "In 1803 the Court says that **a law against the Constitution is not law**, and that it is for the judges to say so."),
            ("diffuse vs concentrated", "In the diffuse system **any judge** can set the law aside in a case. In the concentrated one a single court decides, with effect for everyone."),
            ("who can ask", "Someone with a **concrete case**. The courts do not answer abstract questions."),
        ],
        "auto": [],
        "summary": {
            "overview": "Where judicial review comes from and how the diffuse and concentrated systems differ in who decides and for whom.",
            "decisions": [], "action_items": ["Read chapter 7 before Thursday"], "open_questions": [],
            "topics": ["Judicial review", "Marbury v. Madison", "Standing"],
        },
        "segments": [("others", "Today we look at where judicial review comes from."), ("others", "Start with Marbury versus Madison, eighteen oh three.")],
        "assists": [],
    },
    "short": [
        ("Call with the printer about the box samples", ["suppliers"], "Samples arrive on the 14th. The matte finish costs 4% more and takes three extra days.", 1260, 6),
        ("Interview: support, second round", ["hiring"], "Strong on written answers, less experience with refunds. Next step: a paid trial day.", 2710, 9),
        ("Roadmap, first pass", ["team"], "Three themes for the quarter: onboarding, invoices and search. No dates yet.", 3340, 13),
    ],
    "notes": [
        ("Pricing plan", ["pricing"], "Team plan: USD 29 per seat. Launch on November 5. Owner: Marta Gómez."),
        ("Support handbook", ["support"], "Answer within one working day. Refunds under USD 100 need no approval."),
    ],
    "chat": (
        "What did we decide about pricing?",
        "The new pricing page goes live on **November 5** and Marta Gómez owns it [1]. The Team plan stays at USD 29 per seat [2].\n\n"
        "The annual plan with a discount is still open: nobody decided it [1].",
    ),
}

ES = {
    "budget": {
        "title": "Reunión semanal",
        "tags": ["equipo", "precios"],
        "cues": "presupuesto Q3, ¿bajar?\nfecha página precios\n¿plan anual?\ngente para soporte",
        "enhanced": [
            ("presupuesto Q3, ¿bajar?", "Julián propone **recortar 10% de marketing** para sumar dos personas a soporte. Marta quiere ver el impacto en leads antes del viernes."),
            ("fecha página precios", "La página nueva de precios sale el **5 de noviembre**. La lleva Marta Gómez, y el plan Equipo queda en USD 29 por persona."),
            ("¿plan anual?", "**Queda pendiente** si se ofrece un plan anual con descuento. Se vuelve a hablar la semana que viene."),
            ("gente para soporte", "Dos personas, al principio medio tiempo. **Ana escribe el aviso**."),
        ],
        "auto": [("Bajas", "Ana cuenta que la mayoría de las bajas llega en el **primer mes**, antes de la segunda factura.")],
        "summary": {
            "overview": "El equipo acordó publicar la página nueva de precios el 5 de noviembre y estudiar un recorte del 10% en marketing para pagar dos personas de soporte. El plan anual queda pendiente.",
            "decisions": ["La página de precios sale el 5 de noviembre", "El plan Equipo queda en USD 29 por persona"],
            "action_items": ["Marta: impacto del recorte en leads, antes del viernes", "Ana: aviso para soporte"],
            "open_questions": ["¿Ofrecemos un plan anual con descuento?"],
            "topics": ["Presupuesto", "Precios", "Soporte"],
        },
        "segments": [
            ("others", "Empecemos por el presupuesto. Creo que podemos recortar diez por ciento de marketing y sumar dos personas a soporte."),
            ("you", "¿Qué pasa con los leads si hacemos eso?"),
            ("others", "Marta, ¿podés mirar el impacto antes del viernes?"),
            ("others", "Sí. Y la página nueva de precios está lista, puede salir el cinco de noviembre."),
            ("you", "¿Cambia el plan Equipo?"),
            ("others", "No, queda en veintinueve dólares por persona."),
            ("others", "¿Necesitamos un plan anual con descuento?"),
            ("you", "Dejémoslo pendiente y lo hablamos la semana que viene."),
        ],
        "assists": [("¿Quién lleva la página de precios?", "La lleva Marta Gómez, y sale el 5 de noviembre [1].", [{"title": "Plan de precios", "kind": "note"}])],
    },
    "class": {
        "title": "Constitucional, unidad 4: control de constitucionalidad",
        "tags": ["clase"],
        "cues": "marbury v madison\ndifuso vs concentrado\nquién puede pedirlo",
        "enhanced": [
            ("marbury v madison", "En 1803 la Corte dice que **una ley contraria a la Constitución no es ley**, y que les toca a los jueces decirlo."),
            ("difuso vs concentrado", "En el sistema difuso **cualquier juez** puede dejar de aplicar la ley en un caso. En el concentrado decide un solo tribunal, con efecto para todos."),
            ("quién puede pedirlo", "Alguien con un **caso concreto**. Los tribunales no contestan preguntas abstractas."),
        ],
        "auto": [],
        "summary": {
            "overview": "De dónde viene el control de constitucionalidad y en qué se diferencian el sistema difuso y el concentrado: quién decide y para quién.",
            "decisions": [], "action_items": ["Leer el capítulo 7 antes del jueves"], "open_questions": [],
            "topics": ["Control de constitucionalidad", "Marbury v. Madison", "Legitimación"],
        },
        "segments": [("others", "Hoy vemos de dónde viene el control de constitucionalidad."), ("others", "Empecemos con Marbury contra Madison, mil ochocientos tres.")],
        "assists": [],
    },
    "short": [
        ("Llamada con la imprenta por las muestras de cajas", ["proveedores"], "Las muestras llegan el 14. El acabado mate cuesta 4% más y suma tres días.", 1260, 6),
        ("Entrevista: soporte, segunda ronda", ["búsquedas"], "Muy bien en respuestas escritas, menos experiencia con devoluciones. Sigue: un día de prueba pago.", 2710, 9),
        ("Plan del trimestre, primera pasada", ["equipo"], "Tres temas para el trimestre: primeros pasos, facturas y búsqueda. Todavía sin fechas.", 3340, 13),
    ],
    "notes": [
        ("Plan de precios", ["precios"], "Plan Equipo: USD 29 por persona. Sale el 5 de noviembre. La lleva Marta Gómez."),
        ("Manual de soporte", ["soporte"], "Contestar dentro de un día hábil. Las devoluciones de menos de USD 100 no necesitan aprobación."),
    ],
    "chat": (
        "¿Qué decidimos sobre los precios?",
        "La página nueva de precios sale el **5 de noviembre** y la lleva Marta Gómez [1]. El plan Equipo queda en USD 29 por persona [2].\n\n"
        "El plan anual con descuento sigue pendiente: nadie lo decidió [1].",
    ),
}
