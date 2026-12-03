# ruff: noqa: E501  (les textes sont longs exprès : faciles à modifier)
"""Les textes du calendrier : les 24 surprises, les éléments du village et les chansons.

C'est ici qu'on personnalise (prénoms des enfants, blagues, défis...).
"""
# (type, texte, réponse). La réponse ne sert qu'aux devinettes et aux
# blagues : elle s'affiche quand on touche l'écran une deuxième fois.
# Types : "bienvenue", "blague", "devinette", "defi", "soir".
# Pas d'émojis ni de « » : la police de l'écran ne les connaît pas.
SURPRISES = [
    ("bienvenue", "Bienvenue au village de Noël ! Chaque jour, ouvre le cadeau : une surprise t'attend et le village grandit.", None),
    ("blague", "Que fait un renne quand il est fatigué ?", "Il se renne-dort !"),
    ("defi", "Fabrique un flocon en papier et colle-le sur une fenêtre.", None),
    ("devinette", "Je suis tout blanc, je fonds au soleil et j'ai une carotte pour nez. Qui suis-je ?", "Un bonhomme de neige !"),
    ("devinette", "J'ai un chapeau mais pas de tête, et un pied mais pas de chaussure. Qui suis-je ?", "Un champignon !"),
    ("blague", "Quel est le comble pour un sapin ?", "Avoir les boules !"),
    ("devinette", "J'ai une grande barbe blanche et je travaille une seule nuit par an. Qui suis-je ?", "Le Père Noël !"),
    ("blague", "Quel est le comble pour un bonhomme de neige ?", "Attraper un coup de chaud !"),
    ("devinette", "Qu'est-ce qui monte toujours et ne redescend jamais ?", "Ton âge !"),
    ("defi", "Ce soir, regarde le ciel avec un adulte : combien d'étoiles arrives-tu à compter ?", None),
    ("blague", "Pourquoi les bonshommes de neige n'aiment pas l'été ?", "Parce qu'ils finissent en flaque !"),
    ("blague", "Quel est l'animal le plus heureux ?", "Le hibou, parce que sa femme est chouette !"),
    ("defi", "Chante une chanson de Noël à quelqu'un de ta famille.", None),
    ("devinette", "Je dors le jour, je chasse la nuit et je fais hou-hou. Qui suis-je ?", "La chouette !"),
    ("defi", "Fais un dessin de Noël et offre-le à quelqu'un que tu aimes.", None),
    ("devinette", "Je suis plein de trous, mais je garde quand même l'eau. Qui suis-je ?", "Une éponge !"),
    ("devinette", "J'ai des aiguilles mais je ne sais pas coudre. Qui suis-je ?", "Le sapin !"),
    ("blague", "Comment appelle-t-on un chat tombé dans un pot de peinture le jour de Noël ?", "Un chat-peint de Noël !"),
    ("defi", "Aide à mettre la table ce soir, sans qu'on te le demande !", None),
    ("blague", "Quel est le comble pour un électricien ?", "Ne pas être au courant !"),
    ("devinette", "Qu'est-ce qui a des dents mais ne mange jamais ?", "Un peigne !"),
    ("defi", "Fais un gros câlin à chaque personne de la maison.", None),
    ("devinette", "Je commence la nuit et je finis le matin. Qui suis-je ?", "La lettre N !"),
    ("soir", "Ce soir, prépare un verre de lait et des biscuits pour le Père Noël... et une carotte pour les rennes !", None),
]
# Ce qui apparaît dans le village chaque jour (même ordre que SURPRISES).
# (nom, x, y) : x/y sert à faire briller le nouvel élément.
ELEMENTS = [
    ("le grand sapin", 72, 150),
    ("la maison", 126, 165),
    ("la lumière aux fenêtres", 126, 164),
    ("le bonhomme de neige", 226, 175),
    ("la lune", 245, 66),
    ("le petit sapin", 262, 175),
    ("la guirlande du sapin", 72, 160),
    ("le renard", 252, 208),
    ("la cheminée qui fume", 140, 125),
    ("l'étoile du sapin", 72, 106),
    ("le lampadaire", 188, 150),
    ("le chapeau et l'écharpe", 226, 152),
    ("l'église au loin", 207, 155),
    ("la chouette", 188, 120),
    ("la couronne de la porte", 126, 180),
    ("la luge", 118, 210),
    ("les boules du petit sapin", 262, 178),
    ("le chat sur le toit", 116, 136),
    ("le lapin", 192, 210),
    ("les aurores boréales", 160, 72),
    ("les étoiles filantes", 160, 60),
    ("la guirlande lumineuse", 166, 148),
    ("les cadeaux", 70, 204),
    ("le traîneau du Père Noël", 160, 90),
]
CARD_STYLES = {
    # type: (titre, couleur)
    "bienvenue": ("Bienvenue !", (200, 40, 55)),
    "blague": ("Blague", (230, 115, 20)),
    "devinette": ("Devinette", (130, 70, 200)),
    "defi": ("Défi du jour", (30, 140, 70)),
    "soir": ("Ce soir...", (200, 40, 55)),
}
SONGS = (
    ("Vive le vent", 230,
     "E5:1 E5:1 E5:2 E5:1 E5:1 E5:2 E5:1 G5:1 C5:1.5 D5:.5 E5:4 "
     "F5:1 F5:1 F5:1.5 F5:.5 F5:1 E5:1 E5:1 E5:.5 E5:.5 E5:1 D5:1 D5:1 E5:1 D5:2 G5:2 "
     "E5:1 E5:1 E5:2 E5:1 E5:1 E5:2 E5:1 G5:1 C5:1.5 D5:.5 E5:4 "
     "F5:1 F5:1 F5:1.5 F5:.5 F5:1 E5:1 E5:1 E5:.5 E5:.5 G5:1 G5:1 F5:1 D5:1 C5:4"),
    ("Mon beau sapin", 300,
     "G4:1 C5:1.5 C5:.5 C5:1 D5:1.5 E5:.5 E5:1.5 E5:.5 D5:.5 E5:.5 F5:1 B4:1 D5:1 C5:2 "
     "G5:.5 G5:.5 E5:.5 A5:1.5 G5:.5 G5:.5 F5:.5 F5:1.5 F5:.5 F5:.5 D5:.5 G5:1.5 F5:.5 F5:.5 E5:.5 E5:1.5 "
     "G4:1 C5:1.5 C5:.5 C5:1 D5:1.5 E5:.5 E5:1.5 E5:.5 D5:.5 E5:.5 F5:1 B4:1 D5:1 C5:2"),
    ("Douce nuit", 190,
     "G4:3 A4:1 G4:2 E4:6 G4:3 A4:1 G4:2 E4:6 D5:4 D5:2 B4:6 C5:4 C5:2 G4:6 "
     "A4:4 A4:2 C5:3 B4:1 A4:2 G4:3 A4:1 G4:2 E4:6 A4:4 A4:2 C5:3 B4:1 A4:2 G4:3 A4:1 G4:2 E4:6 "
     "D5:4 D5:2 F5:3 D5:1 B4:2 C5:6 E5:6 C5:2 G4:2 E4:2 G4:3 F4:1 D4:2 C4:6"),
    ("Joyeux Noël", 260,
     "G4:1 C5:1 C5:.5 D5:.5 C5:.5 B4:.5 A4:1 A4:1 A4:1 D5:1 D5:.5 E5:.5 D5:.5 C5:.5 B4:1 G4:1 G4:1 "
     "E5:1 E5:.5 F5:.5 E5:.5 D5:.5 C5:1 A4:1 G4:.5 G4:.5 A4:1 D5:1 B4:1 C5:3"),
)
# Quand on découvre un élément, sa petite scène se joue tout de suite
EVENT_FOR_DAY = {4: "coucou", 8: "renard", 14: "chouette", 18: "chat", 19: "lapin", 21: "etoile", 24: "traineau"}
