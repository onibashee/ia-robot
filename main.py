# -*- coding: utf-8 -*-
"""
Pipou — avatar vocal animé, branché sur une IA locale (Ollama).

Application Kivy : APK Android (Buildozer / GitHub Actions) et Linux pour tester.
- L'avatar est dessiné en vectoriel (repère 340 x 390 du SVG d'origine).
- Discussion en streaming avec Ollama (/api/chat).
- Voix : synthèse Android (TextToSpeech) et reconnaissance vocale Android.
"""
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import wave
from array import array
from functools import partial

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import (Color, Ellipse, Line, Mesh, PopMatrix, PushMatrix,
                           Rectangle, Rotate, RoundedRectangle, Scale, Translate)
from kivy.graphics.tesselator import TYPE_POLYGONS, WINDING_ODD, Tesselator
from kivy.graphics.texture import Texture
from kivy.metrics import dp, sp
from kivy.storage.jsonstore import JsonStore
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import platform

ANDROID = platform == 'android'

# ============================================================================
#  Réglages par défaut
# ============================================================================
DEFAUTS = {
    'url': 'http://192.168.1.63:11434',
    'modele': 'gemma4:e4b',
    'prenom': 'Thomas',
    'personnalite': ("Tu es Pipou, un petit robot assistant vocal, mignon, drôle "
                     "et un brin taquin. Tu tutoies {prenom} et tu lui parles comme un ami."),
    'voix': True,
    'vitesse': 1.0,
    'hauteur': 1.1,
    'mains_libres': False,
    'veille': 300,
    'robot': True,          # voix robotique
    'effet': .7,            # intensité de l'effet robot (0 à 1)
    'gresil': .5,           # grésillement (0 à 1)
    'tampons': True,        # phrases d'attente pendant qu'il réfléchit
}

# Phrases dites pendant que l'IA prépare sa réponse
TAMPONS = [
    "Hmm, je consulte mes circuits…",
    "Attends, je fais chauffer mes petits neurones en silicium.",
    "Bip boup… calcul en cours.",
    "Une seconde, je demande à mon grille-pain intérieur.",
    "Oh, bonne question ! Laisse-moi réfléchir.",
    "Je fouille dans mes tiroirs à idées…",
    "Chargement de la sagesse… quatre-vingts pour cent.",
    "Ça mouline, ça mouline !",
    "Patience, mes engrenages tournent à fond.",
    "Je relis mon manuel d'utilisation, deux secondes.",
    "Pfiou, ça c'est du lourd. Je réfléchis.",
    "Attends, je mets mon chapeau de penseur.",
    "Bzzzt… connexion au cerveau principal.",
    "Je compte jusqu'à mille et je reviens. Un, deux…",
    "Laisse-moi interroger le grand ordinateur.",
    "Euh… oui… non… attends, ça vient !",
    "Hop, je mets ta question dans le mixeur.",
    "Mes voyants clignotent, c'est bon signe !",
    "Je secoue ma petite antenne pour capter l'idée.",
    "Oh là là, ça fait des étincelles là-dedans.",
]
# Relances si la réponse tarde vraiment
RELANCES = [
    "Ça arrive, promis !",
    "Encore un petit instant, mon cerveau est un peu lent aujourd'hui.",
    "Presque prêt… enfin, je crois.",
    "Toujours là ! Je réfléchis très fort.",
    "Le serveur pédale, le serveur pédale…",
    "Ne bouge pas, j'y suis presque.",
]

CONSIGNES = (
    "Règles de forme : réponds en français, en phrases courtes et naturelles, car ta réponse "
    "est lue à voix haute (pas de listes, pas de markdown, pas d'émojis). Commence TOUJOURS ta "
    "réponse par UNE balise entre crochets qui décrit ton humeur ou ce que fait ton corps, "
    "choisie dans cette liste : [content] [rire] [triste] [surpris] [colere] [amour] [neutre] "
    "[danse] [chante] [saut] [salut] [guitare] [toupie]. "
    "Exemple : « [rire] Ha ! Elle est bonne, celle-là. »"
)

LIBELLES = {'veille': 'En veille', 'ecoute': "Je t'écoute…", 'reflexion': 'Je réfléchis…',
            'parole': 'Je parle', 'erreur': 'Oups, souci de connexion'}

# Balise d'humeur -> (expression des yeux, routine jouée après avoir parlé)
HUMEURS = {
    'content': ('heureux', 'penche'), 'joie': ('heureux', 'penche'), 'rire': ('heureux', 'rire'),
    'triste': ('triste', None), 'surpris': ('surpris', 'sursaut'), 'colere': ('colere', None),
    'amour': ('coeur', 'coeur'), 'neutre': (None, None),
}

# nom : (durée en s, poids au tirage au hasard, libellé)
ROUTINES = {
    'danse': (6.4, 3, 'Danse'), 'regarde': (3.7, 3, 'Regarde autour'),
    'penche': (2.6, 2, 'Penche la tête'), 'saut': (1.4, 2, 'Saut'), 'salut': (2.5, 2, 'Salut'),
    'baille': (2.6, 1, 'Bâillement'), 'tourne': (1.7, 1, 'Vrille'), 'rire': (1.6, 0, 'Rire'),
    'glisse': (4.0, 2, 'Glissade'), 'clin': (1.4, 2, "Clin d'œil"), 'coeur': (3.2, 1, 'Câlin'),
    'etoiles': (2.6, 1, 'Confettis'), 'eternue': (2.4, 1, 'Atchoum'), 'vertige': (3.0, 0, 'Vertige'),
    'toupie': (1.6, 1, 'Toupie'), 'mediter': (5.0, 1, 'Méditation'), 'guitare': (4.0, 2, 'Air guitare'),
    'chante': (3.6, 2, 'Chante'), 'sursaut': (1.2, 0, 'Sursaut'),
}

# Petites commandes gérées sans passer par l'IA (phrases courtes)
COMMANDES = [
    (r'\bdanse', 'danse', 'Attention, ça va swinguer !'),
    (r'\b(dors|dodo|bonne nuit)\b', 'dodo', 'Bonne nuit…'),
    (r'\b(saute|saut)\b', 'saut', 'Hop !'),
    (r'\bchante', 'chante', 'La la laaa !'),
    (r'\b(c[aâ]lin|bisou)', 'coeur', 'Oh, viens là !'),
    (r'\bguitare', 'guitare', 'Un petit solo pour toi !'),
    (r'\b(toupie|tourne)\b', 'toupie', 'Wiiiii !'),
    (r'\bm[ée]dite', 'mediter', 'Ommmm…'),
    (r'\b(moonwalk|glisse)', 'glisse', 'Regarde-moi glisser !'),
    (r'\br[ée]veille', 'reveil', 'Je suis réveillé !'),
    (r"\bclin d.?(oe|œ)il", 'clin', 'Hé hé.'),
    (r'\b(atchoum|[ée]ternue)', 'eternue', 'Atchoum !'),
]

CONFETTIS = [(1, .42, .62), (1, .88, .4), (.62, .91, 1), (.6, 1, .7), (1, 1, 1), (.75, .6, 1)]


# ============================================================================
#  Outils de dessin
# ============================================================================
def hx(c, a=1.0):
    c = c.lstrip('#')
    return (int(c[0:2], 16) / 255., int(c[2:4], 16) / 255., int(c[4:6], 16) / 255., a)


def borne(v, a, b):
    return a if v < a else b if v > b else v


def kf(p, pts):
    """Images clés façon CSS : p dans [0,1], pts = ((position, valeur), ...)."""
    if p <= pts[0][0]:
        return pts[0][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if p <= b:
            u = (p - a) / (b - a) if b > a else 1.
            u = u * u * (3 - 2 * u)
            return va + (vb - va) * u
    return pts[-1][1]


def _quad(a, b, c, t):
    m = 1 - t
    return (m * m * a[0] + 2 * m * t * b[0] + t * t * c[0], m * m * a[1] + 2 * m * t * b[1] + t * t * c[1])


def _cub(a, b, c, d, t):
    m = 1 - t
    return (m ** 3 * a[0] + 3 * m * m * t * b[0] + 3 * m * t * t * c[0] + t ** 3 * d[0],
            m ** 3 * a[1] + 3 * m * m * t * b[1] + 3 * m * t * t * c[1] + t ** 3 * d[1])


def trace(cmds, n=12):
    """Mini chemin SVG : ('M',p) ('L',p) ('Q',c,p) ('C',c1,c2,p) -> liste de points."""
    pts, cur = [], None
    for c in cmds:
        if c[0] in 'ML':
            cur = c[1]
            pts.append(cur)
        elif c[0] == 'Q':
            pts += [_quad(cur, c[1], c[2], i / n) for i in range(1, n + 1)]
            cur = c[2]
        elif c[0] == 'C':
            pts += [_cub(cur, c[1], c[2], c[3], i / n) for i in range(1, n + 1)]
            cur = c[3]
    return pts


def plat(pts):
    return [v for p in pts for v in p]


def ouvrir(cx, cy, rot=0., sx=1., sy=1., tx=0., ty=0.):
    """Ouvre une transformation autour du pivot (cx, cy), comme transform-origin en CSS."""
    PushMatrix()
    Translate(cx + tx, cy + ty)
    if rot:
        Rotate(angle=rot, axis=(0, 0, 1), origin=(0, 0))
    if sx != 1. or sy != 1.:
        Scale(sx, sy, 1)
    Translate(-cx, -cy)


def local(x, y, rot=0., s=1.):
    PushMatrix()
    Translate(x, y)
    if rot:
        Rotate(angle=rot, axis=(0, 0, 1), origin=(0, 0))
    if s != 1.:
        Scale(s, s, 1)


def fan(cx, cy, pts):
    """Forme pleine en éventail depuis un point central (cœurs, étoiles, bouche)."""
    pts = list(pts) + [pts[0]]
    v = [cx, cy, 0, 0]
    for x, y in pts:
        v += [x, y, 0, 0]
    Mesh(vertices=v, indices=list(range(len(pts) + 1)), mode='triangle_fan')


_FORMES = {}


def remplir(nom, pts):
    """Polygone quelconque rempli (triangulé une seule fois puis mis en cache)."""
    if nom not in _FORMES:
        tess = Tesselator()
        tess.add_contour(plat(pts))
        tess.tesselate(WINDING_ODD, TYPE_POLYGONS)
        _FORMES[nom] = [(list(v), list(i)) for v, i in tess.meshes]
    for v, i in _FORMES[nom]:
        Mesh(vertices=v, indices=i, mode='triangle_fan')


# Formes reprises du SVG d'origine
BRAS_G = trace([('M', (100, 232)), ('C', (76, 218), (66, 192), (74, 172)),
                ('C', (78, 162), (92, 162), (96, 172)), ('C', (102, 188), (106, 206), (116, 222))])
BRAS_D = trace([('M', (236, 244)), ('C', (262, 250), (270, 272), (264, 294)),
                ('C', (260, 304), (248, 302), (246, 292)), ('C', (244, 274), (238, 260), (228, 250))])
CORPS = trace([('M', (110, 232)), ('C', (110, 214), (132, 204), (170, 204)),
               ('C', (208, 204), (230, 214), (230, 232)), ('L', (224, 300)),
               ('C', (220, 326), (196, 338), (170, 338)), ('C', (144, 338), (120, 326), (116, 300))])
COL = trace([('M', (136, 240)), ('Q', (170, 256), (204, 240)), ('L', (200, 254)), ('Q', (170, 268), (140, 254))])
REFLET = plat(trace([('M', (112, 92)), ('Q', (140, 82), (168, 86))]))

COEUR = [(16 * math.sin(t) ** 3 / 17.,
          -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 17.)
         for t in [i * 2 * math.pi / 40 for i in range(40)]]
ETOILE = [(math.cos(-math.pi / 2 + k * math.pi / 5) * (1 if k % 2 == 0 else .45),
           math.sin(-math.pi / 2 + k * math.pi / 5) * (1 if k % 2 == 0 else .45)) for k in range(10)]


def forme_unite(pts, cx, cy, taille, rot=0.):
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return [(cx + (x * c - y * s) * taille, cy + (x * s + y * c) * taille) for x, y in pts]


def texture_radiale(n=96):
    tex = Texture.create(size=(n, n), colorfmt='rgba')
    buf = bytearray()
    c = (n - 1) / 2.
    for y in range(n):
        for x in range(n):
            d = min(1., math.hypot(x - c, y - c) / (c * 1.05))
            buf += bytes((255, 255, 255, int(255 * (1 - d) ** 1.6)))
    tex.blit_buffer(bytes(buf), colorfmt='rgba', bufferfmt='ubyte')
    return tex


# ============================================================================
#  L'avatar
# ============================================================================
class Avatar(Widget):
    BASE = dict(ax=0., ay=0., arot=0., asx=1., asy=1., trot=0., tty=0., bg=0., bd=0.,
                yx=0., yy=0., sy=1., ye=1., lum=0.)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.tex = texture_radiale()
        self.t = 0.
        self.etat = 'veille'
        self.dort = False
        self.routine, self.rt, self.suite, self.apres = None, 0., None, None
        self._emis, self._fois, self._br = {}, set(), None
        self.p = dict(self.BASE)
        self.phase, self.flotte = 0., 0.
        self.parts = []
        self.cl, self.cligne_t, self.prochain_cligne = 1., -1., 2.
        self.saccade, self.prochaine_saccade = (0., 0.), 1.5
        self.regard = None
        self.inclinaison = 0.
        self.emotion, self.emotion_fin = None, 0.
        self.niveau_cible, self.niveau, self.simuler, self._sim = 0., 0., False, 0.
        self.bavarde = False      # vrai quand un son sort (phrases d'attente, voix robot)
        self.derniere_activite = time.time()
        self.delai_dodo = 300
        self.fond, self.fond2 = hx('#8f9ef5'), hx('#7b8bef')
        self.accent = hx('#9fe8ff')
        self.ant_a = self.ant_v = self._mvt = self._max = 0.
        self._idee = 0.
        self.prochaine_routine = 6.
        self.repere = (0., 0., 1.)
        self.on_etat = None
        self._secoue = 0.
        Clock.schedule_interval(self._tic, 1 / 30.)
        if ANDROID:
            Clock.schedule_once(lambda dt: self._capteurs(), 1)

    # ------------------------------------------------------------------ API
    def activite(self):
        self.derniere_activite = time.time()

    def _signaler(self):
        if self.on_etat:
            self.on_etat('Zzz…' if self.dort else LIBELLES[self.etat])

    def changer_etat(self, e):
        if e not in LIBELLES:
            e = 'veille'
        prec, self.etat = self.etat, e
        self.activite()
        if e != 'veille':
            self.dort = False
            self.arreter_routine()
        self.simuler = (e == 'parole')
        if e != 'parole':
            self.niveau_cible = 0.
        if e == 'veille' and prec == 'parole':
            self.jouer(self.apres or 'penche')   # petit air satisfait après avoir répondu
            self.apres = None
        self.prochaine_routine = 4 + random.random() * 8
        self._signaler()

    def jouer(self, nom):
        if nom == 'dodo':
            return self.endormir()
        if nom == 'reveil':
            return self.reveiller() if self.dort else self.jouer('salut')
        if nom not in ROUTINES:
            return
        self.dort = False
        self.arreter_routine()
        self.routine, self.rt = nom, 0.
        self._emis, self._fois = {}, set()
        self.activite()
        self._signaler()

    def arreter_routine(self):
        self.routine, self._br = None, None
        self.prochaine_routine = 4 + random.random() * 8

    def endormir(self):
        if self.dort:
            return
        self.arreter_routine()
        self.dort = True
        self._signaler()

    def reveiller(self):
        if not self.dort:
            return
        self.dort = False
        self.activite()
        self.jouer('baille')
        self.suite = 'salut'
        self._signaler()

    def tirer(self):
        liste = [(n, r[1]) for n, r in ROUTINES.items() if r[1] > 0]
        x = random.random() * sum(p for _, p in liste)
        for n, p in liste:
            x -= p
            if x < 0:
                return n
        return 'regarde'

    def emettre(self, typ, x, y, vx=0., vy=-35., vie=1.6, taille=1., couleur=(1, 1, 1),
                g=0., vr=0., rot=0.):
        self.parts.append(dict(type=typ, x=x, y=y, vx=vx, vy=vy, vie=vie, age=0., taille=taille,
                               couleur=couleur, g=g, vr=vr, rot=rot))
        if len(self.parts) > 180:
            del self.parts[0]

    def idee(self):
        """Ampoule au-dessus de la tête quand la réponse arrive."""
        self._idee = 1.4
        self.emettre('ampoule', 258, 36, vy=-12, vie=1.4, taille=1.)

    # ---------------------------------------------------------- capteurs
    def _capteurs(self):
        try:
            from plyer import accelerometer
            accelerometer.enable()
            self._acc = accelerometer
            Clock.schedule_interval(self._lire_acc, .1)
        except Exception:
            self._acc = None

    def _lire_acc(self, dt):
        try:
            v = self._acc.acceleration
        except Exception:
            return False
        if not v or v[0] is None:
            return
        x, y, z = v
        self.inclinaison = borne(-x * 1.6, -14, 14)          # il se penche avec la tablette
        if abs(math.sqrt(x * x + y * y + z * z) - 9.81) > 11 and time.time() - self._secoue > 3:
            self._secoue = time.time()                       # on le secoue !
            if self.dort:
                self.reveiller()
            elif self.etat == 'veille':
                self.jouer('vertige')

    # ------------------------------------------------------------ toucher
    def vers_local(self, x, y):
        ox, oy, s = self.repere
        return (x - ox) / s, (oy - y) / s

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        self.activite()
        if self.dort:
            self.reveiller()
            return True
        info = dict(t0=time.time(), dist=0., fait=False, ev=None)
        touch.ud['jc'] = info
        self.regard = self.vers_local(*touch.pos)
        if touch.is_double_tap and self.etat == 'veille':
            self.jouer('etoiles')
            info['fait'] = True
        else:
            info['ev'] = Clock.schedule_once(partial(self._appui_long, touch), .65)
        touch.grab(self)
        return True

    def _appui_long(self, touch, dt):
        info = touch.ud.get('jc')
        if info and not info['fait'] and info['dist'] < dp(25) and self.etat == 'veille':
            info['fait'] = True
            self.jouer('coeur')

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_move(touch)
        info = touch.ud.get('jc')
        self.regard = self.vers_local(*touch.pos)
        if info:
            info['dist'] += math.hypot(touch.dx, touch.dy)
            if (not info['fait'] and info['dist'] > dp(260) and time.time() - info['t0'] < .8
                    and self.etat == 'veille'):
                info['fait'] = True
                self.jouer('vertige')
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_up(touch)
        touch.ungrab(self)
        self.regard = None
        info = touch.ud.get('jc')
        if not info:
            return True
        if info['ev']:
            info['ev'].cancel()
        if (not info['fait'] and time.time() - info['t0'] < .35 and info['dist'] < dp(20)
                and self.etat == 'veille'):
            lx, ly = self.vers_local(*touch.pos)
            if ly < 206:     # sur la tête
                self.jouer(random.choice(['rire', 'saut', 'clin', 'sursaut', 'rire', 'chante']))
            else:            # chatouilles sur le ventre
                self.jouer('rire')
        return True

    # ---------------------------------------------------------- outils
    def _chaque(self, cle, intervalle, horloge=None):
        h = self.rt if horloge is None else horloge
        d = self._emis.get(cle)
        if d is None or h - d >= intervalle or h < d:
            self._emis[cle] = h
            return True
        return False

    def _une_fois(self, cle):
        if cle in self._fois:
            return False
        self._fois.add(cle)
        return True

    def _note(self):
        x, y = random.choice(((58, 90), (272, 70), (40, 160), (292, 150)))
        self.emettre('note', x, y, vx=9 + random.random() * 8, vy=-32, vr=10,
                     taille=.9 + random.random() * .4)

    def _eclat(self, x0=60, x1=280, y0=30, y1=140, couleur=(1, 1, 1)):
        self.emettre('eclat', random.uniform(x0, x1), random.uniform(y0, y1), vy=-14,
                     vie=.9, taille=random.uniform(.5, 1.), couleur=couleur, vr=120)

    # ========================================================== routines
    def _r_danse(self, t, C):
        p = (t % .8) / .8
        C['ay'] = kf(p, ((0, 0), (.25, -14), (.5, 0), (.75, -14), (1, 0)))
        C['arot'] = kf(p, ((0, -5), (.25, 0), (.5, 5), (.75, 0), (1, -5)))
        C['trot'] = kf(p, ((0, -7), (.5, 7), (1, -7)))
        C['bg'] = kf(p, ((0, -35), (.5, 25), (1, -35)))
        C['bd'] = kf(p, ((0, 0), (.5, -110), (1, 0)))
        if self._chaque('note', .55):
            self._note()
        return 'heureux'

    def _r_regarde(self, t, C):
        p = t / 3.6
        C['yx'] = kf(p, ((0, 0), (.15, -12), (.35, -12), (.5, 12), (.7, 12), (.85, 0), (1, 0)))
        C['yy'] = kf(p, ((0, 0), (.15, 1), (.35, 1), (.5, -4), (.7, -4), (.85, 4), (1, 0)))
        C['trot'] = kf(p, ((0, 0), (.15, -6), (.35, -6), (.5, 6), (.7, 6), (1, 0)))

    def _r_penche(self, t, C):
        C['trot'], C['bd'] = -13, -20
        return 'heureux'

    def _r_saut(self, t, C):
        p = t / 1.3
        C['asx'] = kf(p, ((0, 1), (.15, 1.08), (.4, .95), (.55, 1), (.78, 1.1), (.9, .97), (1, 1)))
        C['asy'] = kf(p, ((0, 1), (.15, .88), (.4, 1.06), (.55, 1), (.78, .86), (.9, 1.03), (1, 1)))
        C['ay'] = kf(p, ((0, 0), (.15, 0), (.4, -55), (.55, -60), (.78, 0), (1, 0)))
        C['arot'] = kf(p, ((0, 0), (.4, 0), (.55, -6), (.78, 0)))
        C['bg'] = kf(p, ((0, 0), (.3, -40), (.6, -40), (1, 0)))
        C['bd'] = kf(p, ((0, 0), (.3, -120), (.6, -120), (1, 0)))
        if p > .78 and self._une_fois('atterrit'):
            for _ in range(7):
                self.emettre('eclat', 170 + random.uniform(-70, 70), 365, vx=random.uniform(-40, 40),
                             vy=-30 - random.random() * 40, vie=.6, taille=.6)
        return 'heureux'

    def _r_salut(self, t, C):
        C['bg'] = kf(t / 2.4, ((0, 0), (.15, -22), (.3, 8), (.45, -22), (.6, 8), (.75, -22), (.9, 8), (1, 0)))
        C['trot'] = 5

    def _r_baille(self, t, C):
        C.update(trot=-4, tty=-4, bg=-30, bd=-130, sy=.35)
        self._br = .9 if t < 2.1 else None

    def _r_tourne(self, t, C):
        p = t / 1.6
        C['ay'] = kf(p, ((0, 0), (.3, -20), (.6, -20), (1, 0)))
        C['asx'] = kf(p, ((0, 1), (.3, -1), (.6, 1), (1, 1)))
        return 'heureux'

    def _r_rire(self, t, C):
        q = (t % .36) / .36
        C['ay'] = kf(q, ((0, 0), (.5, -6), (1, 0)))
        C['arot'] = kf(q, ((0, -2), (.5, 2), (1, -2)))
        self._br = .45 + .2 * abs(math.sin(t * 18))
        return 'heureux'

    def _r_glisse(self, t, C):
        w = 2 * math.pi * t / 4
        C.update(ax=40 * math.sin(w), arot=-7 * math.cos(w), ay=-5 * abs(math.sin(t * 6)),
                 bg=-20 + 25 * math.sin(t * 6), bd=-30 - 25 * math.sin(t * 6), trot=6 * math.sin(t * 3))
        if self._chaque('note', .7):
            self._note()
        return 'heureux'

    def _r_clin(self, t, C):
        C['trot'] = 6
        if .15 < t < 1.15:
            self._br = .12
            return 'clin'
        self._br = None

    def _r_coeur(self, t, C):
        C.update(ay=-6 * abs(math.sin(t * 3)), arot=4 * math.sin(t * 2), bg=30, bd=-30)
        if self._chaque('coeur', .3):
            self.emettre('coeur', random.uniform(100, 240), random.uniform(40, 90),
                         vx=random.uniform(-15, 15), vy=-45, vie=1.8, taille=random.uniform(.7, 1.3),
                         couleur=hx('#ff6b9d')[:3], vr=random.uniform(-30, 30))
        return 'coeur'

    def _r_etoiles(self, t, C):
        if self._une_fois('confettis'):
            for _ in range(46):
                self.emettre('confetti', 170 + random.uniform(-20, 20), 120, vx=random.uniform(-150, 150),
                             vy=random.uniform(-230, -80), g=300, vie=random.uniform(1.4, 2.2),
                             couleur=random.choice(CONFETTIS), vr=random.uniform(-400, 400),
                             rot=random.uniform(0, 360))
        C.update(ay=-18 * abs(math.sin(t * 5)), bg=-40, bd=-120)
        if self._chaque('etoile', .25):
            self.emettre('etoile', random.uniform(70, 270), random.uniform(30, 120), vy=-20, vie=1.,
                         taille=random.uniform(.5, .9), couleur=(1, .93, .55), vr=90)
        return 'etoile'

    def _r_eternue(self, t, C):
        if t < 1.1:
            u = t / 1.1
            C.update(trot=-12 * u, tty=-6 * u)
            self._br = .25 * u
            return 'plisse' if t > .45 else None
        if t < 1.45:
            C.update(trot=14, tty=8, ay=6, arot=4)
            self._br = .8
            if self._une_fois('atchoum'):
                for _ in range(14):
                    self.emettre('goutte', 172, 178, vx=random.uniform(-150, 150), vy=random.uniform(-90, 30),
                                 g=320, vie=.9, taille=random.uniform(.6, 1.2), couleur=(.75, .92, 1))
            return 'plisse'
        self._br = None
        return 'surpris' if t < 2. else None

    def _r_vertige(self, t, C):
        C.update(arot=9 * math.sin(t * 5), ax=6 * math.sin(t * 2.5), trot=-10 * math.sin(t * 4 + 1))
        return 'spirale'

    def _r_toupie(self, t, C):
        p = t / 1.6
        C['asx'] = math.cos(p * 4 * math.pi)
        C['ay'] = kf(p, ((0, 0), (.2, -25), (.8, -25), (1, 0)))
        C['bg'], C['bd'] = -60, -60
        if self._chaque('eclat', .12):
            self._eclat(80, 260, 150, 330)
        return 'heureux'

    def _r_mediter(self, t, C):
        p = t / 5.
        lev = kf(p, ((0, 0), (.2, 1), (.8, 1), (1, 0)))
        C.update(ay=-30 * lev + 3 * math.sin(t * 2), bg=-50 * lev, bd=-70 * lev, lum=.5 * lev)
        if self._chaque('eclat', .4):
            self._eclat(couleur=(.8, 1, .95))
        return 'dodo' if .12 < p < .88 else None

    def _r_guitare(self, t, C):
        C.update(bg=-75, bd=-40 + 18 * math.sin(t * 28), trot=6 * math.sin(t * 2 * math.pi / .5),
                 ay=-5 * abs(math.sin(t * 6.28)))
        if self._chaque('note', .35):
            self._note()
        return 'heureux'

    def _r_chante(self, t, C):
        self._br = .35 + .45 * abs(math.sin(t * 7))
        C.update(trot=6 * math.sin(t * 2), arot=3 * math.sin(t * 2), bg=-30 + 10 * math.sin(t * 2))
        if self._chaque('note', .45):
            self._note()
        return 'heureux'

    def _r_sursaut(self, t, C):
        p = t / 1.2
        C['ay'] = kf(p, ((0, 0), (.15, -22), (.5, -5), (1, 0)))
        if p < .6:
            C['bg'], C['bd'] = -50, -130
        if self._une_fois('exclam'):
            self.emettre('exclam', 262, 44, vy=-10, vie=1.)
        return 'surpris'

    # ======================================================= boucle
    def _tic(self, dt):
        dt = min(max(dt, 1e-3), .1)
        self.t += dt
        t = self.t
        maintenant = time.time()

        # Sommeil
        if (self.etat == 'veille' and not self.dort and not self.routine
                and maintenant - self.derniere_activite > self.delai_dodo):
            self.endormir()

        # Fin de routine
        if self.routine:
            self.rt += dt
            if self.rt >= ROUTINES[self.routine][0]:
                self.arreter_routine()
                if self.suite:
                    n, self.suite = self.suite, None
                    self.jouer(n)
                self._signaler()

        # Routine au hasard quand il s'ennuie
        if self.etat == 'veille' and not self.dort and not self.routine and self.regard is None:
            self.prochaine_routine -= dt
            if self.prochaine_routine <= 0:
                self.jouer(self.tirer())

        # ---- Pose cible
        C = dict(self.BASE)
        e = self.etat
        if self.dort:
            C.update(trot=7, tty=4, bg=55)
            if self._chaque('zzz', 1., t):
                self.emettre('zzz', 250, 70, vx=26 / 3., vy=-20, vie=3., taille=random.choice((.7, .9, 1.1)))
        elif e == 'veille':
            self.prochaine_saccade -= dt
            if self.prochaine_saccade <= 0:
                self.prochaine_saccade = 1.5 + random.random() * 3.5
                self.saccade = (random.uniform(-4, 4), random.uniform(-3, 3)) if random.random() < .7 else (0, 0)
            C['yx'], C['yy'] = self.saccade
            C['asy'] = 1 + .012 * math.sin(t * 2.2)
            C['arot'] = self.inclinaison
        elif e == 'ecoute':
            C.update(trot=4 + 2 * math.sin(t * 3), ye=1.1, lum=.67 + .33 * math.cos(t * 2 * math.pi / 1.2))
        elif e == 'reflexion':
            C.update(yx=6 * math.sin(t * 2 * math.pi / 2.4), yy=-5, trot=-5, bd=-95,
                     lum=.4 + .2 * math.cos(t * 2 * math.pi / .6))
        elif e == 'parole':
            C.update(trot=2.5 * math.sin(t * 4.5), bd=-25 + 12 * math.sin(t * 2.3),
                     bg=-10 + 8 * math.sin(t * 1.7), lum=1.)
        elif e == 'erreur':
            C.update(trot=-8, tty=4, bg=60, lum=1.)

        if self.regard is not None and not self.dort:      # il suit ton doigt
            lx, ly = self.regard
            C['yx'] = borne((lx - 170) / 8., -12, 12)
            C['yy'] = borne((ly - 126) / 10., -8, 8)
            C['trot'] += C['yx'] * .5

        rexpr = None
        if self.routine:
            rexpr = getattr(self, '_r_' + self.routine)(self.rt, C)

        # ---- Lissage (équivalent des transitions CSS)
        k = 1 - math.exp(-dt * (22 if self.routine else 9))
        P = self.p
        for cle, v in C.items():
            P[cle] += (v - P[cle]) * k

        # Flottement permanent (plus lent quand il dort)
        self.phase += dt * 2 * math.pi / (7. if self.dort else 4.)
        self.flotte = -10 * (.5 - .5 * math.cos(self.phase))

        # Clignement
        self.prochain_cligne -= dt
        if self.prochain_cligne <= 0:
            if not self.dort and e != 'reflexion':
                self.cligne_t = 0.
            self.prochain_cligne = .3 if random.random() < .18 else 2.5 + random.random() * 3.5
        self.cl = 1.
        if self.cligne_t >= 0:
            self.cligne_t += dt
            u = self.cligne_t / .18
            if u >= 1:
                self.cligne_t = -1.
            else:
                self.cl = 1 - .92 * math.sin(math.pi * u)

        # Bouche
        if (self.simuler and e == 'parole') or self.bavarde:
            self._sim -= dt
            if self._sim <= 0:
                self._sim = .07
                self.niveau_cible = .05 if random.random() < .25 else .3 + random.random() * .7
        self.niveau += (self.niveau_cible - self.niveau) * .4
        if self._br is not None:
            bouche = self._br
        else:
            bouche = self.niveau if (e == 'parole' or self.bavarde) else 0.

        # Antenne à ressort : elle réagit aux mouvements du corps
        mvt = P['trot'] + P['arot']
        v_rot = (mvt - self._mvt) / dt
        v_x = (P['ax'] - self._max) / dt
        self._mvt, self._max = mvt, P['ax']
        acc = -90 * self.ant_a - 7 * self.ant_v - v_rot * 3. - v_x * .8
        self.ant_v += acc * dt
        self.ant_a = borne(self.ant_a + self.ant_v * dt, -40, 40)

        # Particules
        for q in self.parts:
            q['age'] += dt
            q['vy'] += q['g'] * dt
            q['x'] += q['vx'] * dt
            q['y'] += q['vy'] * dt
            q['rot'] += q['vr'] * dt
        self.parts = [q for q in self.parts if q['age'] < q['vie']]
        self._idee = max(0., self._idee - dt)

        # Expression des yeux
        expr = rexpr
        if expr is None:
            if self.dort:
                expr = 'dodo'
            elif self.emotion and maintenant < self.emotion_fin:
                expr = self.emotion
            elif e == 'erreur':
                expr = 'triste'
            else:
                expr = 'ronds'

        # Couleurs d'ambiance
        cible_f = hx('#5d68b8') if self.dort else hx('#8f9ef5')
        cible_f2 = hx('#4b55a3') if self.dort else hx('#7b8bef')
        cible_a = hx('#ff8a8a') if e == 'erreur' else hx('#9fe8ff')
        kc = 1 - math.exp(-dt * 2.5)
        self.fond = tuple(a + (b - a) * kc for a, b in zip(self.fond, cible_f))
        self.fond2 = tuple(a + (b - a) * kc for a, b in zip(self.fond2, cible_f2))
        self.accent = tuple(a + (b - a) * kc * 3 for a, b in zip(self.accent, cible_a))

        self.dessiner(expr, bouche)

    # ======================================================= dessin
    def dessiner(self, expr, bouche):
        P, t = self.p, self.t
        W, H = Window.size
        self.canvas.clear()
        with self.canvas:
            Color(*self.fond2)
            Rectangle(pos=(0, 0), size=(W, H))
            Color(*self.fond)
            r = max(W, H) * 1.15
            cx, cy = self.center_x, self.y + self.height * .62
            Rectangle(texture=self.tex, pos=(cx - r / 2, cy - r / 2), size=(r, r))

            s = min(self.width / 340., self.height / 390.) * .94
            ox, oy = self.center_x - 170 * s, self.center_y + 195 * s
            self.repere = (ox, oy, s)
            PushMatrix()
            Translate(ox, oy)
            Scale(s, -s, 1)                      # repère du SVG : y vers le bas

            self._d_ondes()
            self._d_ombre()
            PushMatrix()
            Translate(0, self.flotte)
            ouvrir(170, 340, P['arot'], P['asx'], P['asy'], P['ax'], P['ay'])
            self._d_corps()
            if self.routine == 'guitare':
                self._d_guitare()
            ouvrir(170, 200, P['trot'], ty=P['tty'])
            self._d_tete(expr, bouche)
            PopMatrix()
            self._d_extras()
            PopMatrix()
            PopMatrix()
            self._d_particules()
            PopMatrix()

    def _d_ondes(self):
        if self.etat != 'ecoute':
            return
        for i in range(3):
            u = ((self.t + i * .6) % 1.8) / 1.8
            Color(1, 1, 1, .55 * (1 - u))
            Line(circle=(170, 140, 70 + 80 * u), width=1.2)

    def _d_ombre(self):
        P = self.p
        lev = -self.flotte / 10.
        saut = borne(-P['ay'] / 60., 0, 1)
        sc = 1 - .18 * lev - .4 * saut
        Color(*hx('#2b2f7a', max(.05, .25 - .1 * lev - .12 * saut)))
        Ellipse(pos=(170 + P['ax'] - 62 * sc, 372 - 9 * sc), size=(124 * sc, 18 * sc))

    def _d_corps(self):
        P = self.p
        Color(*hx('#e3dff0'))
        ouvrir(100, 232, P['bg'])
        remplir('bg', BRAS_G)
        PopMatrix()
        ouvrir(236, 244, P['bd'])
        remplir('bd', BRAS_D)
        PopMatrix()
        Color(*hx('#d9d5e9'))
        remplir('corps', CORPS)
        Color(1, 1, 1, .6)
        Ellipse(pos=(126, 214), size=(56, 94))
        Color(*hx('#17171f'))
        remplir('col', COL)
        Color(*hx('#1d1d29'))
        RoundedRectangle(pos=(152, 190), size=(36, 20), radius=[8])
        # Petite LED sur le torse
        a = .25 + .75 * P['lum']
        Color(*self.accent[:3], .3 * a)
        Ellipse(pos=(162, 287), size=(16, 16))
        Color(*self.accent[:3], a)
        Ellipse(pos=(166, 291), size=(8, 8))

    def _d_guitare(self):
        ouvrir(176, 282, -22)
        Color(*hx('#7a4a2a'))
        Line(points=[160, 282, 70, 282], width=4)
        RoundedRectangle(pos=(56, 276), size=(18, 12), radius=[3])
        Color(*hx('#ff9f43'))
        Ellipse(pos=(168, 258), size=(50, 50))
        Ellipse(pos=(146, 264), size=(38, 38))
        Color(*hx('#5a3418'))
        Ellipse(pos=(170, 276), size=(14, 14))
        Color(1, 1, 1, .5)
        Line(points=[214, 283, 70, 283], width=.6)
        PopMatrix()

    def _couleur_antenne(self, expr):
        if self.etat == 'erreur':
            return hx('#ff8a8a')
        if expr == 'coeur':
            return hx('#ff6b9d')
        if expr == 'etoile' or self._idee > 0:
            return hx('#ffe066')
        if self.dort:
            return hx('#aab3ff', .5)
        a = 1.
        if self.etat in ('ecoute', 'parole'):
            a = .55 + .45 * math.sin(self.t * 8)
        return (*self.accent[:3], a)

    def _d_tete(self, expr, bouche):
        P, t = self.p, self.t
        # Antenne
        ang = math.radians(self.ant_a)
        bx, by, L = 170, 62, 30
        ax_, ay_ = bx + L * math.sin(ang), by - L * math.cos(ang)
        Color(*hx('#1d1d29'))
        Line(points=[bx, by, ax_, ay_], width=1.7, cap='round')
        c = self._couleur_antenne(expr)
        Color(c[0], c[1], c[2], .3 * c[3])
        Ellipse(pos=(ax_ - 11, ay_ - 11), size=(22, 22))
        Color(*c)
        Ellipse(pos=(ax_ - 6, ay_ - 6), size=(12, 12))
        # Écouteurs et lumières
        Color(*hx('#1d1d29'))
        RoundedRectangle(pos=(58, 104), size=(26, 72), radius=[13])
        RoundedRectangle(pos=(256, 104), size=(26, 72), radius=[13])
        if P['lum'] > .02:
            for x in (63, 271):
                Color(*self.accent[:3], .35 * P['lum'])
                RoundedRectangle(pos=(x - 3, 119), size=(12, 42), radius=[6])
                Color(*self.accent[:3], P['lum'])
                RoundedRectangle(pos=(x, 122), size=(6, 36), radius=[3])
        # Coque
        Color(*hx('#d8d4e8'))
        RoundedRectangle(pos=(72, 58), size=(196, 148), radius=[62])
        Color(*hx('#f8f7fc'))
        RoundedRectangle(pos=(72, 58), size=(196, 140), radius=[62])
        # Visière
        Color(*hx('#0d0d15'))
        RoundedRectangle(pos=(92, 78), size=(156, 108), radius=[46])
        Color(*hx('#2a2a3d', .55))
        RoundedRectangle(pos=(98, 82), size=(144, 66), radius=[40])
        Color(1, 1, 1, .12)
        Line(points=REFLET, width=3, cap='round')
        # Yeux
        ouvrir(170, 126, sx=P['ye'], sy=P['ye'], tx=P['yx'], ty=P['yy'])
        self._d_yeux(expr)
        PopMatrix()
        self._d_bouche(expr, bouche)
        # Bulle de nez quand il dort
        if self.dort:
            rb = 3 + 6 * (.5 + .5 * math.sin(t * 1.3))
            Color(.8, .95, 1, .35)
            Ellipse(pos=(190 - rb, 170 - rb), size=(2 * rb, 2 * rb))
            Color(1, 1, 1, .7)
            Line(circle=(190, 170, rb), width=1)

    def _d_yeux(self, expr):
        P, t = self.p, self.t
        for g, a in ((3.5, .16), (0., 1.)):        # halo lumineux puis trait net
            for i, (cx, cy) in enumerate(((136, 126), (204, 126))):
                Color(1, 1, 1, a)
                sy = P['sy'] * self.cl
                if expr in ('ronds', 'triste', 'colere', 'surpris') or (expr == 'clin' and i == 1):
                    r1, r2 = (22, 7) if expr == 'surpris' else (19, 11)
                    if expr == 'triste':
                        sy *= .85
                    ouvrir(cx, cy, sy=max(sy, .06))
                    Line(circle=(cx, cy, r1), width=2.5 + g)
                    Ellipse(pos=(cx - r2 - g, cy - r2 - g), size=(2 * (r2 + g), 2 * (r2 + g)))
                    PopMatrix()
                    if expr in ('triste', 'colere'):
                        sgn = 1 if i == 0 else -1
                        hi, lo = (cy - 34, cy - 26) if expr == 'triste' else (cy - 24, cy - 34)
                        Line(points=[cx - 18 * sgn, lo, cx + 14 * sgn, hi], width=2.5 + g, cap='round')
                elif expr == 'heureux' or expr == 'clin':
                    Line(points=plat(trace([('M', (cx - 16, cy + 6)), ('Q', (cx, cy - 16), (cx + 16, cy + 6))])),
                         width=3.5 + g, cap='round')
                elif expr == 'dodo':
                    Line(points=plat(trace([('M', (cx - 14, cy + 2)), ('Q', (cx, cy + 12), (cx + 14, cy + 2))])),
                         width=3 + g, cap='round')
                elif expr == 'coeur':
                    Color(*hx('#ff6b9d', a))
                    sc = 1 + .12 * math.sin(t * 8)
                    fan(cx, cy + 2, forme_unite(COEUR, cx, cy, (20 + g) * sc))
                elif expr == 'etoile':
                    Color(1, .93, .55, a)
                    fan(cx, cy, forme_unite(ETOILE, cx, cy, 21 + g, t * 90 * (1 if i else -1)))
                elif expr == 'spirale':
                    sens = 1 if i == 0 else -1
                    pts = []
                    for k in range(56):
                        ang = k * .34 + t * 8 * sens
                        rr = k * .36
                        pts += [cx + rr * math.cos(ang), cy + rr * math.sin(ang)]
                    Line(points=pts, width=2 + g * .6)
                elif expr == 'croix':
                    Line(points=[cx - 13, cy - 13, cx + 13, cy + 13], width=3 + g, cap='round')
                    Line(points=[cx + 13, cy - 13, cx - 13, cy + 13], width=3 + g, cap='round')
                elif expr == 'plisse':
                    sgn = 1 if i == 0 else -1
                    Line(points=[cx - 12 * sgn, cy - 10, cx + 10 * sgn, cy, cx - 12 * sgn, cy + 10],
                         width=3.2 + g, cap='round', joint='round')

    def _d_bouche(self, expr, n):
        for g, a in ((3., .16), (0., 1.)):
            Color(1, 1, 1, a)
            if self.dort or (expr == 'dodo' and n < .04):
                Line(points=plat(trace([('M', (165, 162)), ('Q', (170, 167), (175, 162))])), width=2 + g, cap='round')
            elif n >= .04:
                h, l = 4 + n * 18, 10 + n * 6
                haut = trace([('M', (170 - l, 160)), ('Q', (170, 160 - h * .35), (170 + l, 160))])
                bas = trace([('M', (170 + l, 160)), ('Q', (170, 160 + h), (170 - l, 160))])
                if g:
                    Line(points=plat(haut + bas[1:]), width=g, close=True)
                else:
                    fan(170, 160 + h * .3, haut + bas[1:-1])
            elif expr == 'triste' or self.etat == 'erreur':
                Line(points=plat(trace([('M', (160, 166)), ('Q', (170, 158), (180, 166))])), width=2 + g, cap='round')
            elif expr == 'surpris':
                Line(circle=(170, 163, 5), width=2 + g)
            elif expr == 'colere':
                Line(points=[159, 163, 165, 160, 171, 164, 177, 160, 181, 163], width=2 + g, cap='round')
            elif expr in ('heureux', 'coeur', 'etoile', 'clin'):
                Line(points=plat(trace([('M', (157, 158)), ('Q', (170, 172), (183, 158))])), width=2.2 + g, cap='round')
            else:
                Line(points=plat(trace([('M', (160, 160)), ('Q', (170, 168), (180, 160))])), width=2 + g, cap='round')

    def _d_extras(self):
        t = self.t
        if self.etat == 'reflexion':
            for i, (x, y, r) in enumerate(((248, 44, 5), (264, 34, 6), (283, 22, 7))):
                u = ((t - i * .2) % 1.2) / 1.2
                v = .5 - .5 * math.cos(2 * math.pi * u)
                Color(1, 1, 1, .25 + .75 * v)
                Ellipse(pos=(x - r, y - r - 6 * v), size=(2 * r, 2 * r))
        if self.routine == 'vertige':
            for k in range(3):
                ang = t * 4 + k * 2.094
                Color(1, .93, .55, .95)
                x, y = 170 + 72 * math.cos(ang), 48 + 14 * math.sin(ang)
                fan(x, y, forme_unite(ETOILE, x, y, 8, t * 200))
        if self.etat == 'erreur':
            Color(*hx('#ff8a8a', .6 + .4 * math.sin(t * 6)))
            Line(points=[266, 20, 266, 42], width=3, cap='round')
            Ellipse(pos=(263, 48), size=(6, 6))

    def _d_particules(self):
        for q in self.parts:
            u = q['age'] / q['vie']
            a = min(1., u / .15) * (1 - max(0., (u - .6) / .4))
            typ, c, s = q['type'], q['couleur'], q['taille']
            Color(c[0], c[1], c[2], a)
            if typ == 'zzz':
                s *= .6 + .7 * u
            local(q['x'], q['y'], q['rot'], s)
            if typ == 'note':
                Ellipse(pos=(-7, -5), size=(12, 10))
                Line(points=[4, 0, 4, -22], width=1.4)
                Line(points=[4, -22, 12, -15], width=1.6)
            elif typ == 'zzz':
                Line(points=[-8, -8, 8, -8, -8, 8, 8, 8], width=1.8, joint='round')
            elif typ == 'coeur':
                fan(0, 1, forme_unite(COEUR, 0, 0, 11))
            elif typ == 'etoile':
                fan(0, 0, forme_unite(ETOILE, 0, 0, 10))
            elif typ == 'confetti':
                Rectangle(pos=(-4, -2), size=(8, 4))
            elif typ == 'goutte':
                Ellipse(pos=(-3, -3), size=(6, 6))
            elif typ == 'eclat':
                Line(points=[-8, 0, 8, 0], width=1.2)
                Line(points=[0, -8, 0, 8], width=1.2)
            elif typ == 'ampoule':
                pop = min(1., u * 5)
                Scale(pop, pop, 1)
                Color(1, .88, .4, a)
                Ellipse(pos=(-11, -16), size=(22, 22))
                for k in range(8):
                    ang = k * math.pi / 4
                    Line(points=[16 * math.cos(ang), -5 + 16 * math.sin(ang),
                                 22 * math.cos(ang), -5 + 22 * math.sin(ang)], width=1.3)
                Color(.75, .75, .82, a)
                Rectangle(pos=(-6, 6), size=(12, 7))
            elif typ == 'exclam':
                Color(*hx('#ffe066', a))
                Line(points=[0, -14, 0, 4], width=2.5, cap='round')
                Ellipse(pos=(-3, 9), size=(6, 6))
            PopMatrix()


# ============================================================================
#  Voix (synthèse) et oreille (reconnaissance)
# ============================================================================
def effet_robot(entree, sortie, intensite=.7, gresil=.5, accel=1.1):
    """Petite voix de robot : plus aiguë, métallique, numérique, avec un grésillement de radio."""
    with wave.open(entree, 'rb') as w:
        nc, sw, fr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        brut = w.readframes(n)
    if sw != 2 or n < 10:
        raise ValueError('WAV 16 bits attendu')
    a = array('h')
    a.frombytes(brut)
    if sys.byteorder == 'big':
        a.byteswap()
    if nc > 1:
        a = a[::nc]
    # 1. Petite voix : rééchantillonnage (plus aiguë et un peu plus rapide)
    m = int(len(a) / accel)
    pic0 = max(1, max(abs(v) for v in a))
    x = [a[int(i * accel)] / pic0 * .9 for i in range(m)]
    rnd = random.random
    ring = 2 * math.pi * 52. / fr                 # modulation en anneau : timbre métallique
    k_ring = .5 * intensite
    d = max(1, int(fr * .0035))                    # écho très court : résonance de boîte en fer
    bits = 2 ** (11 - int(4 * intensite))          # réduction de bits : grain numérique
    tenue = 1 + int(2 * intensite)                 # échantillonnage bloqué
    env, pop, val = 0., 0., 0.
    deb = int(fr * .06)
    y = [0.] * (m + deb + int(fr * .08))
    for i in range(deb):                           # petit « bip » avant de parler
        y[i] = .18 * math.sin(2 * math.pi * (1500 + 900 * i / deb) * i / fr) * (1 - i / deb)
    for i in range(m):
        s = x[i]
        s = s * (1 - k_ring) + s * math.sin(ring * i) * k_ring * 1.6
        if i >= d:
            s += .45 * intensite * x[i - d]
        if i % tenue == 0:
            val = round(s * bits) / bits
        s = val
        env += (abs(s) - env) * .004
        s += (rnd() - .5) * gresil * (.003 + .35 * env)    # souffle qui suit la voix
        if rnd() < .0009 * gresil:                         # petits craquements
            pop = (rnd() - .5) * 1.1 * gresil
        s += pop
        pop *= .55
        y[deb + i] = s
    g = .9 / max(1e-6, max(abs(v) for v in y))
    out = array('h', (int(max(-1., min(1., v * g)) * 32767) for v in y))
    if sys.byteorder == 'big':
        out.byteswap()
    with wave.open(sortie, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(fr)
        w.writeframes(out.tobytes())


class Voix:
    """Synthèse vocale. En mode robot : texte -> fichier WAV -> effet -> lecture.
    Les phrases passent à la chaîne (on prépare la suivante pendant que la précédente est lue)."""

    def __init__(self, dossier):
        self.dossier = dossier
        os.makedirs(dossier, exist_ok=True)
        self.ok = False
        self.vitesse, self.hauteur = 1., 1.
        self.robot, self.effet, self.gresil = True, .7, .5
        self.a_synth = []          # (numéro, texte) en attente de synthèse
        self.en_cours = None       # synthèse en cours
        self.traitements = 0       # effets en cours de calcul
        self.pret = {}             # numéro -> fichier prêt à jouer (None = sauté)
        self.seq, self.prochain = 0, 0
        self.lecteur = None
        self._finis = set()
        self._essais = 0
        if ANDROID:
            try:
                from jnius import autoclass, PythonJavaClass, java_method
                activite = autoclass('org.kivy.android.PythonActivity').mActivity
                self.TTS = autoclass('android.speech.tts.TextToSpeech')
                self.Locale = autoclass('java.util.Locale')
                self.HashMap = autoclass('java.util.HashMap')
                self.MediaPlayer = autoclass('android.media.MediaPlayer')
                self.tts = self.TTS(activite, None)
                voix = self

                class Fini(PythonJavaClass):
                    __javainterfaces__ = ['android/speech/tts/TextToSpeech$OnUtteranceCompletedListener']
                    __javacontext__ = 'app'

                    @java_method('(Ljava/lang/String;)V')
                    def onUtteranceCompleted(self, uid):
                        voix._finis.add(uid)

                self._ecouteur = Fini()            # garder une référence (sinon ramassé)
                self.tts.setOnUtteranceCompletedListener(self._ecouteur)
                self.ok = True
            except Exception as e:
                print('Voix indisponible :', e)
        else:
            self.cmd = shutil.which('espeak-ng') or shutil.which('espeak')
            self.joueur = shutil.which('paplay') or shutil.which('aplay')
            self.ok = bool(self.cmd and self.joueur)
        Clock.schedule_interval(self._pomper, .08)

    def regler(self, vitesse, hauteur, robot=True, effet=.7, gresil=.5):
        self.vitesse, self.hauteur = vitesse, hauteur
        self.robot, self.effet, self.gresil = robot, effet, gresil

    def _android_prepare(self):
        self.tts.setLanguage(self.Locale.FRANCE)
        self.tts.setSpeechRate(float(self.vitesse))
        self.tts.setPitch(float(self.hauteur))

    # ------------------------------------------------------------ API
    def dire(self, texte):
        texte = (texte or '').strip()
        if not texte or not self.ok:
            return
        if ANDROID and not self.robot:              # voix normale : directement par Android
            try:
                self._android_prepare()
                self.tts.speak(texte, self.TTS.QUEUE_ADD, None)
            except Exception as e:
                print('Erreur voix :', e)
            return
        self.a_synth.append((self.seq, texte))
        self.seq += 1

    def joue(self):
        """Vrai pendant que le son sort vraiment (sert à faire bouger la bouche)."""
        if ANDROID and not self.robot:
            try:
                return bool(self.tts.isSpeaking())
            except Exception:
                return False
        l = self.lecteur
        if l is None:
            return False
        try:
            en_cours = l.isPlaying() if ANDROID else l.poll() is None
        except Exception:
            en_cours = False
        if not en_cours:
            if ANDROID:
                try:
                    l.release()
                except Exception:
                    pass
            self.lecteur = None
        return en_cours

    def parle(self):
        """Vrai tant qu'il reste quelque chose à dire (synthèse, effet ou lecture)."""
        attente = any(k >= self.prochain for k in self.pret)
        return bool(self.a_synth or self.en_cours or self.traitements or attente or self.joue())

    def stop(self):
        self.a_synth = []
        self.pret = {}
        self.prochain = self.seq
        self.en_cours = None
        try:
            if ANDROID and self.ok:
                self.tts.stop()
        except Exception:
            pass
        l, self.lecteur = self.lecteur, None
        try:
            if l is not None:
                if ANDROID:
                    l.stop()
                    l.release()
                elif l.poll() is None:
                    l.kill()
        except Exception:
            pass

    def fermer(self):
        self.stop()
        if ANDROID and self.ok:
            try:
                self.tts.shutdown()
            except Exception:
                pass

    # ----------------------------------------------------- mécanique
    def _pomper(self, dt):
        if not self.ok:
            return
        # 1) synthèse de la phrase suivante
        if self.en_cours is None and self.a_synth:
            num, texte = self.a_synth.pop(0)
            if num >= self.prochain:
                self._synthetiser(num, texte)
        elif self.en_cours is not None and ANDROID:
            self._verifier_synthese()
        # 2) lecture dans l'ordre
        if not self.joue():
            while self.prochain in self.pret:
                chemin = self.pret.pop(self.prochain)
                self.prochain += 1
                if chemin:
                    self._lire(chemin)
                    break

    def _synthetiser(self, num, texte):
        brut = os.path.join(self.dossier, 'brut%d.wav' % (num % 6))
        if ANDROID:
            try:
                if os.path.exists(brut):
                    os.remove(brut)
                self._android_prepare()
                params = self.HashMap()
                uid = 'pipou%d' % num
                params.put('utteranceId', uid)
                r = self.tts.synthesizeToFile(texte, params, brut)
            except Exception as e:
                print('Synthèse :', e)
                r = -1
            if r != 0:                       # moteur pas encore prêt : on réessaie
                self._essais += 1
                if self._essais < 60:
                    self.a_synth.insert(0, (num, texte))
                else:
                    self._essais = 0
                    self.pret[num] = None
                return
            self._essais = 0
            self.en_cours = dict(num=num, uid=uid, brut=brut, t0=time.time(), taille=-1, stable=0)
        else:
            self.en_cours = dict(num=num)

            def fil():
                try:
                    subprocess.run([self.cmd, '-v', 'fr', '-s', str(int(165 * self.vitesse)),
                                    '-p', str(int(50 * self.hauteur)), '-w', brut, texte],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
                    self._effet(num, brut, en_fil=True)
                except Exception as e:
                    print('Synthèse :', e)
                    self.pret[num] = None
                self.en_cours = None
            threading.Thread(target=fil, daemon=True).start()

    def _verifier_synthese(self):
        c = self.en_cours
        fini = c['uid'] in self._finis
        if not fini and os.path.exists(c['brut']):     # filet de sécurité : fichier qui ne grossit plus
            t = os.path.getsize(c['brut'])
            if t > 2000 and t == c['taille']:
                c['stable'] += 1
            else:
                c['stable'], c['taille'] = 0, t
            fini = c['stable'] >= 7
        if fini:
            self._finis.discard(c['uid'])
            self.en_cours = None
            self.traitements += 1
            threading.Thread(target=self._effet, args=(c['num'], c['brut']), daemon=True).start()
        elif time.time() - c['t0'] > 20:
            self.pret[c['num']] = None
            self.en_cours = None

    def _effet(self, num, brut, en_fil=False):
        if en_fil:
            self.traitements += 1
        chemin = brut
        if self.robot:
            sortie = brut.replace('brut', 'pipou')
            try:
                effet_robot(brut, sortie, self.effet, self.gresil)
                chemin = sortie
            except Exception as e:
                print('Effet robot :', e)
        if num >= self.prochain:
            self.pret[num] = chemin
        self.traitements -= 1

    def _lire(self, chemin):
        try:
            if ANDROID:
                mp = self.MediaPlayer()
                mp.setDataSource(chemin)
                mp.prepare()
                mp.start()
                self.lecteur = mp
            else:
                self.lecteur = subprocess.Popen([self.joueur, chemin],
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            print('Lecture :', e)
            self.lecteur = None


class Oreille:
    CODE = 4242

    def __init__(self, rappel):
        self.rappel = rappel
        self.ok = ANDROID
        if self.ok:
            try:
                from android import activity
                activity.bind(on_activity_result=self._resultat)
            except Exception as e:
                print('Reconnaissance vocale indisponible :', e)
                self.ok = False

    def ecouter(self):
        try:
            from jnius import autoclass
            Intent = autoclass('android.content.Intent')
            RI = autoclass('android.speech.RecognizerIntent')
            intent = Intent(RI.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(RI.EXTRA_LANGUAGE_MODEL, RI.LANGUAGE_MODEL_FREE_FORM)
            intent.putExtra(RI.EXTRA_LANGUAGE, 'fr-FR')
            intent.putExtra(RI.EXTRA_PROMPT, 'Parle à Pipou')
            autoclass('org.kivy.android.PythonActivity').mActivity.startActivityForResult(intent, self.CODE)
            return True
        except Exception as e:
            print('Micro :', e)
            return False

    def _resultat(self, requete, resultat, donnees):
        if requete != self.CODE:
            return
        texte = None
        try:
            if resultat == -1 and donnees is not None:
                from jnius import autoclass
                RI = autoclass('android.speech.RecognizerIntent')
                liste = donnees.getStringArrayListExtra(RI.EXTRA_RESULTS)
                if liste is not None and liste.size() > 0:
                    texte = liste.get(0)
        except Exception as e:
            print('Résultat micro :', e)
        Clock.schedule_once(lambda dt: self.rappel(texte))


# ============================================================================
#  Interface
# ============================================================================
class Bouton(ButtonBehavior, Label):
    def __init__(self, texte, fond=(1, 1, 1, .2), **kw):
        kw.setdefault('font_size', sp(15))
        super().__init__(text=texte, bold=True, **kw)
        self._c = fond
        with self.canvas.before:
            self._col = Color(*fond)
            self._r = RoundedRectangle(radius=[dp(20)])
        self.bind(pos=self._maj, size=self._maj, state=self._etat)

    def _maj(self, *a):
        self._r.pos, self._r.size = self.pos, self.size

    def _etat(self, *a):
        r, g, b, al = self._c
        self._col.rgba = (r, g, b, min(1., al + .25)) if self.state == 'down' else self._c

    def couleur(self, fond):
        self._c = fond
        self._etat()


class Bulle(BoxLayout):
    def __init__(self, texte, moi, **kw):
        super().__init__(size_hint_y=None, height=dp(40), **kw)
        self.lab = Label(text=texte, size_hint=(None, None), font_size=sp(15), padding=(dp(12), dp(9)),
                         halign='left', valign='middle',
                         color=hx('#22264d') if moi else (1, 1, 1, 1))
        with self.lab.canvas.before:
            Color(*(hx('#ffffff', .93) if moi else hx('#1b1d4a', .55)))
            self.fond = RoundedRectangle(radius=[dp(16)])
        self.lab.bind(pos=self._fond, size=self._fond, texture_size=self._taille)
        vide = Widget()
        if moi:
            self.add_widget(vide)
            self.add_widget(self.lab)
        else:
            self.add_widget(self.lab)
            self.add_widget(vide)
        self.bind(width=lambda *a: self.contraindre())

    def contraindre(self):
        maxi = max(dp(140), self.width * .82)
        self.lab.text_size = (None, None)
        self.lab.texture_update()
        if self.lab.texture_size[0] > maxi:
            self.lab.text_size = (maxi, None)
            self.lab.texture_update()
        self._taille()

    def _taille(self, *a):
        self.lab.size = self.lab.texture_size
        self.height = self.lab.height + dp(4)

    def _fond(self, *a):
        self.fond.pos, self.fond.size = self.lab.pos, self.lab.size

    def maj(self, texte):
        self.lab.text = texte
        self.contraindre()


class PanneauChat(BoxLayout):
    def __init__(self, app, **kw):
        super().__init__(orientation='vertical', padding=dp(8), spacing=dp(6), **kw)
        self.app = app
        with self.canvas.before:
            Color(.07, .08, .24, .32)
            self._fond = RoundedRectangle(radius=[dp(20)])
        self.bind(pos=self._maj, size=self._maj)

        haut = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.statut = Label(text='En veille', font_size=sp(16), halign='left', valign='middle')
        self.statut.bind(size=lambda w, s: setattr(w, 'text_size', s))
        noms = {v[2]: k for k, v in ROUTINES.items()}
        noms['Dodo'], noms['Réveil'] = 'dodo', 'reveil'
        self._noms = noms
        self.anims = Spinner(text='Animations', values=sorted(noms), size_hint_x=None, width=dp(128),
                             background_normal='', background_color=(1, 1, 1, .18), font_size=sp(14))
        self.anims.bind(text=self._anim)
        reg = Bouton('Réglages', size_hint_x=None, width=dp(96))
        reg.bind(on_release=lambda *a: app.ouvrir_reglages())
        haut.add_widget(self.statut)
        haut.add_widget(self.anims)
        haut.add_widget(reg)
        self.add_widget(haut)

        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.liste = GridLayout(cols=1, size_hint_y=None, spacing=dp(6), padding=(0, dp(4)))
        self.liste.bind(minimum_height=self.liste.setter('height'))
        self.scroll.add_widget(self.liste)
        self.add_widget(self.scroll)

        bas = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(6))
        self.saisie = TextInput(hint_text='Écris à Pipou…', multiline=False, font_size=sp(16),
                                padding=(dp(12), dp(14)), background_normal='', background_active='',
                                background_color=(1, 1, 1, .93), foreground_color=hx('#22264d'),
                                cursor_color=hx('#5b67d6'))
        self.saisie.text_validate_unfocus = False
        self.saisie.bind(on_text_validate=lambda *a: self._envoyer())
        micro = Bouton('Parler', fond=hx('#ffffff', .3), size_hint_x=None, width=dp(84))
        micro.bind(on_release=lambda *a: app.ecouter())
        env = Bouton('Envoyer', fond=hx('#5b67d6', .9), size_hint_x=None, width=dp(92))
        env.bind(on_release=lambda *a: self._envoyer())
        bas.add_widget(self.saisie)
        bas.add_widget(micro)
        bas.add_widget(env)
        self.add_widget(bas)

    def _maj(self, *a):
        self._fond.pos, self._fond.size = self.pos, self.size

    def _anim(self, spinner, texte):
        if texte in self._noms:
            self.app.jouer_animation(self._noms[texte])
            Clock.schedule_once(lambda dt: setattr(spinner, 'text', 'Animations'), .1)

    def _envoyer(self):
        txt = self.saisie.text
        self.saisie.text = ''
        self.app.envoyer(txt)

    def maj_statut(self, texte):
        self.statut.text = texte

    def ajouter(self, texte, moi):
        b = Bulle(texte, moi)
        self.liste.add_widget(b)
        while len(self.liste.children) > 60:
            self.liste.remove_widget(self.liste.children[-1])
        Clock.schedule_once(lambda dt: b.contraindre(), 0)
        self.descendre()
        return b

    def descendre(self):
        Clock.schedule_once(lambda dt: setattr(self.scroll, 'scroll_y', 0), .05)


class Racine(FloatLayout):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        self.boite = BoxLayout(orientation='vertical', padding=dp(6), spacing=dp(6))
        self.avatar = Avatar()
        self.chat = PanneauChat(app)
        self.boite.add_widget(self.avatar)
        self.boite.add_widget(self.chat)
        self.add_widget(self.boite)
        self.seul = False
        self.btn_mode = Bouton('Avatar seul', size_hint=(None, None), size=(dp(118), dp(38)),
                               pos_hint={'x': .02, 'top': .985}, font_size=sp(13))
        self.btn_mode.bind(on_release=lambda *a: self.basculer())
        self.btn_parler = Bouton('Parler', fond=hx('#ffffff', .28), size_hint=(None, None),
                                 size=(dp(150), dp(54)), pos_hint={'center_x': .5, 'y': .03})
        self.btn_parler.bind(on_release=lambda *a: app.ecouter())
        self.add_widget(self.btn_mode)
        Window.bind(size=lambda *a: self.disposer())
        Clock.schedule_once(lambda dt: self.disposer())

    def basculer(self):
        self.seul = not self.seul
        if self.seul:
            self.boite.remove_widget(self.chat)
            self.add_widget(self.btn_parler)
            self.btn_mode.text = 'Discussion'
        else:
            self.remove_widget(self.btn_parler)
            self.boite.add_widget(self.chat)
            self.btn_mode.text = 'Avatar seul'
        self.disposer()

    def disposer(self):
        W, H = Window.size
        paysage = W > H * 1.1
        self.boite.orientation = 'horizontal' if paysage else 'vertical'
        if self.seul:
            self.avatar.size_hint = (1, 1)
        elif paysage:
            self.avatar.size_hint, self.chat.size_hint = (.52, 1), (.48, 1)
        else:
            self.avatar.size_hint, self.chat.size_hint = (1, .52), (1, .48)


# ============================================================================
#  Application
# ============================================================================
def sans_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


BALISE = re.compile(r'\[\s*[A-Za-zÀ-ÿ]{2,12}\s*\]')
EMOJIS = re.compile('[\U00010000-\U0010FFFF☀-➿️]')


def pour_affichage(txt):
    return BALISE.sub('', txt).lstrip()


def pour_la_voix(txt):
    txt = BALISE.sub('', txt)
    txt = re.sub(r'https?://\S+', '', txt)
    txt = EMOJIS.sub('', txt)
    return re.sub(r'[*_#`>~|]', '', txt).strip()


class PipouApp(App):
    def build(self):
        self.title = 'Pipou'
        Window.clearcolor = hx('#7b8bef')
        Window.softinput_mode = 'below_target'
        if not ANDROID:
            Window.size = (432, 864)
        self.store = JsonStore(os.path.join(self.user_data_dir, 'pipou.json'))
        self.cfg = dict(DEFAUTS)
        if self.store.exists('cfg'):
            self.cfg.update(self.store.get('cfg'))
        self.historique = self.store.get('hist')['messages'] if self.store.exists('hist') else []

        self.voix = Voix(os.path.join(self.user_data_dir, 'voix'))
        self.oreille = Oreille(self.on_entendu)
        self.racine = Racine(self)
        self.avatar, self.ui = self.racine.avatar, self.racine.chat
        self.avatar.on_etat = self.ui.maj_statut
        self.appliquer_cfg()

        self.jeton_id = 0
        self.bulle = None
        self.attente_voix, self.dernier_dire = False, 0.
        for m in self.historique[-8:]:
            self.ui.ajouter(pour_affichage(m['content']), m['role'] == 'user')

        self._sac_tampons, self._tampon_ev = [], None
        Clock.schedule_interval(self._surveiller, .1)
        Clock.schedule_once(lambda dt: self.avatar.jouer('salut'), .8)
        return self.racine

    def on_pause(self):
        return True

    def on_stop(self):
        self.voix.fermer()

    # ---------------------------------------------------------- réglages
    def appliquer_cfg(self):
        self.avatar.delai_dodo = max(30, int(self.cfg.get('veille') or 300))
        c = self.cfg
        self.voix.regler(c['vitesse'], c['hauteur'], c['robot'], c['effet'], c['gresil'])

    def sauver(self):
        self.store.put('cfg', **self.cfg)
        self.store.put('hist', messages=self.historique[-40:])

    def url(self, chemin):
        base = self.cfg['url'].strip().rstrip('/')
        if not base.startswith('http'):
            base = 'http://' + base
        return base + chemin

    def http_json(self, chemin, donnees=None, delai=10):
        corps = json.dumps(donnees).encode('utf-8') if donnees is not None else None
        req = urllib.request.Request(self.url(chemin), data=corps, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=delai) as r:
            return json.loads(r.read().decode('utf-8'))

    def ouvrir_reglages(self):
        c = self.cfg
        grille = GridLayout(cols=1, spacing=dp(8), padding=dp(10), size_hint_y=None)
        grille.bind(minimum_height=grille.setter('height'))

        def titre(t):
            l = Label(text=t, size_hint_y=None, height=dp(24), halign='left', valign='middle',
                      font_size=sp(14), bold=True)
            l.bind(size=lambda w, s: setattr(w, 'text_size', s))
            grille.add_widget(l)
            return l

        def champ(val, hauteur=dp(42), **kw):
            ti = TextInput(text=str(val), size_hint_y=None, height=hauteur, font_size=sp(15), **kw)
            grille.add_widget(ti)
            return ti

        titre('Adresse de ton Ollama')
        i_url = champ(c['url'], multiline=False)
        titre('Modèle')
        ligne = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        i_mod = TextInput(text=c['modele'], multiline=False, font_size=sp(15))
        b_lister = Bouton('Lister', size_hint_x=None, width=dp(90))
        ligne.add_widget(i_mod)
        ligne.add_widget(b_lister)
        grille.add_widget(ligne)
        sp_mod = Spinner(text='Choisir un modèle installé…', values=[], size_hint_y=None, height=dp(40))
        sp_mod.bind(text=lambda w, t: setattr(i_mod, 'text', t) if t in w.values else None)
        grille.add_widget(sp_mod)
        titre('Ton prénom')
        i_pre = champ(c['prenom'], multiline=False)
        titre('Personnalité de Pipou ({prenom} = ton prénom)')
        i_perso = champ(c['personnalite'], hauteur=dp(130), multiline=True)

        choix = {k: c[k] for k in ('voix', 'mains_libres', 'robot', 'tampons')}

        def bascule(cle, libelle):
            b = Bouton('', size_hint_y=None, height=dp(44))

            def maj():
                b.text = '%s : %s' % (libelle, 'oui' if choix[cle] else 'non')
                b.couleur(hx('#5b67d6', .9) if choix[cle] else (1, 1, 1, .15))

            def clic(*a):
                choix[cle] = not choix[cle]
                maj()
            b.bind(on_release=clic)
            maj()
            grille.add_widget(b)

        bascule('voix', 'Réponses lues à voix haute')
        bascule('robot', 'Voix de robot qui grésille')
        bascule('tampons', "Phrases rigolotes pendant l'attente")
        bascule('mains_libres', 'Mains libres (réécoute après chaque réponse)')

        def curseur(libelle, val, mini=.5, maxi=2.):
            l = titre('%s : %.2f' % (libelle, val))
            s = Slider(min=mini, max=maxi, value=val, step=.05, size_hint_y=None, height=dp(36))
            s.bind(value=lambda w, v: setattr(l, 'text', '%s : %.2f' % (libelle, v)))
            grille.add_widget(s)
            return s

        s_vit = curseur('Vitesse de la voix', float(c['vitesse']))
        s_hau = curseur('Hauteur de la voix', float(c['hauteur']))
        s_eff = curseur('Effet robot', float(c['effet']), 0., 1.)
        s_gre = curseur('Grésillement', float(c['gresil']), 0., 1.)
        b_essai = Bouton('Écouter la voix', size_hint_y=None, height=dp(44))
        grille.add_widget(b_essai)
        titre("Il s'endort après (secondes d'inactivité)")
        i_veille = champ(c['veille'], multiline=False, input_filter='int')

        info = Label(text='', size_hint_y=None, height=dp(48), font_size=sp(13), halign='left', valign='middle')
        info.bind(size=lambda w, s: setattr(w, 'text_size', s))
        grille.add_widget(info)

        def dire_info(texte, *a):
            info.text = texte

        def lister(*a):
            self.cfg['url'] = i_url.text.strip()
            dire_info('Recherche des modèles…')

            def fil():
                try:
                    noms = [m['name'] for m in self.http_json('/api/tags').get('models', [])]
                    Clock.schedule_once(lambda dt: (setattr(sp_mod, 'values', noms),
                                                    dire_info('%d modèle(s) trouvé(s).' % len(noms))))
                except Exception as e:
                    msg = 'Impossible de joindre Ollama : %s' % e
                    Clock.schedule_once(lambda dt: dire_info(msg))
            threading.Thread(target=fil, daemon=True).start()
        b_lister.bind(on_release=lister)

        def tester(*a):
            self.cfg['url'] = i_url.text.strip()
            dire_info('Test en cours…')

            def fil():
                try:
                    v = self.http_json('/api/version').get('version', '?')
                    msg = 'Connexion OK — Ollama %s' % v
                except Exception as e:
                    msg = 'Échec : %s' % e
                Clock.schedule_once(lambda dt: dire_info(msg))
            threading.Thread(target=fil, daemon=True).start()

        def effacer(*a):
            self.historique = []
            self.ui.liste.clear_widgets()
            self.sauver()
            dire_info('Conversation effacée.')

        rang = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        b_test = Bouton('Tester', font_size=sp(14))
        b_test.bind(on_release=tester)
        b_eff = Bouton('Tout effacer', font_size=sp(14))
        b_eff.bind(on_release=effacer)
        rang.add_widget(b_test)
        rang.add_widget(b_eff)
        grille.add_widget(rang)
        b_ok = Bouton('Enregistrer', fond=hx('#5b67d6', .95), size_hint_y=None, height=dp(50))
        grille.add_widget(b_ok)

        defil = ScrollView(do_scroll_x=False)
        defil.add_widget(grille)
        popup = Popup(title='Réglages de Pipou', content=defil, size_hint=(.95, .92))
        popup.bind(on_dismiss=lambda *a: self.appliquer_cfg())

        def enregistrer(*a):
            self.cfg.update(url=i_url.text.strip() or DEFAUTS['url'], modele=i_mod.text.strip() or DEFAUTS['modele'],
                            prenom=i_pre.text.strip(), personnalite=i_perso.text.strip() or DEFAUTS['personnalite'],
                            voix=choix['voix'], mains_libres=choix['mains_libres'],
                            robot=choix['robot'], tampons=choix['tampons'],
                            effet=round(s_eff.value, 2), gresil=round(s_gre.value, 2),
                            vitesse=round(s_vit.value, 2), hauteur=round(s_hau.value, 2),
                            veille=int(i_veille.text or 300))
            self.appliquer_cfg()
            self.sauver()
            popup.dismiss()
        b_ok.bind(on_release=enregistrer)

        def essai(*a):
            self.voix.stop()
            self.voix.regler(round(s_vit.value, 2), round(s_hau.value, 2), choix['robot'],
                             round(s_eff.value, 2), round(s_gre.value, 2))
            self.voix.dire("Bip boup ! Je suis Pipou, ton petit robot. Ça grésille un peu, mais c'est mon charme.")
        b_essai.bind(on_release=essai)
        popup.open()

    # ------------------------------------------------------------ voix
    def ecouter(self):
        if not self.oreille.ok:
            self.ui.maj_statut('Micro dispo seulement sur Android')
            return
        self.jeton_id += 1           # coupe une réponse en cours
        self.voix.stop()
        self.attente_voix = False
        self.avatar.changer_etat('ecoute')
        if not self.oreille.ecouter():
            self.avatar.changer_etat('veille')
            self.ui.maj_statut("Pas de reconnaissance vocale sur l'appareil")

    def on_entendu(self, texte):
        if texte:
            self.envoyer(texte)
        else:
            self.avatar.changer_etat('veille')

    def jouer_animation(self, nom):
        self.jeton_id += 1
        self.voix.stop()
        if self.avatar.etat != 'veille':
            self.avatar.changer_etat('veille')
        self.avatar.jouer(nom)

    def _commande(self, texte):
        if len(texte.split()) > 6:
            return False
        bas = texte.lower()
        for motif, nom, reponse in COMMANDES:
            if re.search(motif, bas):
                self.ui.ajouter(reponse, moi=False)
                if self.avatar.etat != 'veille':
                    self.avatar.changer_etat('veille')
                if self.cfg['voix']:
                    self.voix.dire(pour_la_voix(reponse))
                Clock.schedule_once(lambda dt: self.avatar.jouer(nom), .6 if nom == 'dodo' else .1)
                return True
        return False

    # ------------------------------------------------------- discussion
    def prompt_systeme(self):
        perso = self.cfg['personnalite'].replace('{prenom}', self.cfg['prenom'] or 'ton ami')
        return perso + '\n\n' + CONSIGNES

    def envoyer(self, texte):
        texte = (texte or '').strip()
        if not texte:
            return
        self.voix.stop()
        self.attente_voix = False
        self.jeton_id += 1
        self.avatar.activite()
        self.ui.ajouter(texte, moi=True)
        if self._commande(texte):
            return
        self.historique.append({'role': 'user', 'content': texte})
        self.historique = self.historique[-24:]
        self.bulle = self.ui.ajouter('…', moi=False)
        self.brut, self.tag_ok, self.dit, self.premier = '', False, 0, True
        self.routine_apres = None
        self.avatar.emotion = None
        self.avatar.changer_etat('reflexion')
        jid = self.jeton_id
        self._annuler_tampon()
        if self.cfg['tampons']:
            self._tampon_ev = Clock.schedule_once(partial(self._tampon, jid, 0), .7)
        msgs = [{'role': 'system', 'content': self.prompt_systeme()}] + self.historique
        threading.Thread(target=self._fil, args=(jid, msgs), daemon=True).start()

    # ------------------------------------------------ phrases d'attente
    def _piocher(self, liste):
        """Tire une phrase sans répéter tant que le sac n'est pas vide."""
        sac = [p for p in self._sac_tampons if p in liste]
        if not sac:
            sac = list(liste)
            random.shuffle(sac)
            self._sac_tampons = [p for p in self._sac_tampons if p not in liste] + sac
        phrase = sac[0]
        self._sac_tampons.remove(phrase)
        return phrase

    def _tampon(self, jid, n, dt):
        if jid != self.jeton_id or not self.premier or self.avatar.etat != 'reflexion':
            return
        phrase = self._piocher(TAMPONS if n == 0 else RELANCES)
        self.bulle.maj('« %s »' % phrase)
        if self.cfg['voix']:
            self.voix.dire(phrase)
        if n < 2:
            self._tampon_ev = Clock.schedule_once(partial(self._tampon, jid, n + 1), 9)

    def _annuler_tampon(self):
        if self._tampon_ev is not None:
            self._tampon_ev.cancel()
            self._tampon_ev = None

    def _fil(self, jid, msgs):
        try:
            corps = json.dumps({'model': self.cfg['modele'], 'messages': msgs, 'stream': True,
                                'keep_alive': '30m'}).encode('utf-8')
            req = urllib.request.Request(self.url('/api/chat'), data=corps,
                                         headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=300) as r:
                for ligne in r:
                    if jid != self.jeton_id:
                        return
                    ligne = ligne.strip()
                    if not ligne:
                        continue
                    d = json.loads(ligne.decode('utf-8'))
                    if d.get('error'):
                        raise RuntimeError(d['error'])
                    morceau = (d.get('message') or {}).get('content') or ''
                    if morceau:
                        Clock.schedule_once(partial(self._morceau, jid, morceau))
                    if d.get('done'):
                        break
            Clock.schedule_once(partial(self._fin, jid))
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read().decode('utf-8')).get('error', str(e))
            except Exception:
                msg = str(e)
            Clock.schedule_once(partial(self._erreur, jid, msg))
        except Exception as e:
            Clock.schedule_once(partial(self._erreur, jid, str(e)))

    def _balise(self, nom):
        nom = sans_accents(nom.lower().strip())
        if nom in HUMEURS:
            expr, routine = HUMEURS[nom]
            self.avatar.emotion = expr
            self.avatar.emotion_fin = time.time() + 120
            self.routine_apres = routine
        elif nom in ROUTINES:
            self.routine_apres = nom

    def _morceau(self, jid, morceau, dt):
        if jid != self.jeton_id:
            return
        self.brut += morceau
        if not self.tag_ok:
            m = re.match(r'\s*\[([^\]\n]{1,15})\]\s*', self.brut)
            if m:
                self._balise(m.group(1))
                self.brut = self.brut[m.end():]
                self.tag_ok = True
            elif len(self.brut) > 18 or (self.brut.strip() and not self.brut.lstrip().startswith('[')):
                self.tag_ok = True
            else:
                return
        if self.premier and self.brut.strip():
            self.premier = False
            self._annuler_tampon()
            self.avatar.idee()
            if not self.cfg['voix'] or not self.voix.ok:
                self.avatar.changer_etat('parole')
                self.avatar.simuler = False
        self.bulle.maj(pour_affichage(self.brut))
        self.ui.descendre()
        if self.cfg['voix'] and self.voix.ok:
            reste = self.brut[self.dit:]
            fins = list(re.finditer(r'[.!?…:;\n]+[\s"»)]*', reste))
            if fins and fins[-1].end() > 12:
                self._dire(reste[:fins[-1].end()])
                self.dit += fins[-1].end()
        else:      # sans voix : la bouche bouge au rythme des mots reçus
            self.avatar.niveau_cible = .4 + random.random() * .6
            Clock.schedule_once(lambda dt: setattr(self.avatar, 'niveau_cible', .08), .12)

    def _dire(self, texte):
        texte = pour_la_voix(texte)
        if not texte:
            return
        if self.avatar.etat != 'parole':
            self.avatar.changer_etat('parole')
        self.avatar.simuler = False      # la bouche suit le son réel (voir _surveiller)
        self.voix.dire(texte)
        self.attente_voix = True
        self.dernier_dire = time.time()

    def _fin(self, jid, dt):
        if jid != self.jeton_id:
            return
        self._annuler_tampon()
        texte = pour_affichage(self.brut).strip()
        if not texte:
            texte = '(réponse vide)'
            self.bulle.maj(texte)
        self.historique.append({'role': 'assistant', 'content': texte})
        self.sauver()
        self.fini = True
        if self.cfg['voix'] and self.voix.ok:
            self._dire(self.brut[self.dit:])
            if not self.attente_voix:
                self._terminer()
        else:
            Clock.schedule_once(lambda dt: self._terminer(), .5)

    def _surveiller(self, dt):
        son = self.voix.joue() if self.voix.ok else False
        if self.avatar.bavarde and not son:
            self.avatar.niveau_cible = 0.
        self.avatar.bavarde = son
        if (self.attente_voix and getattr(self, 'fini', False) and time.time() - self.dernier_dire > 1.2
                and not self.voix.parle()):
            self.attente_voix = False
            self._terminer()

    def _terminer(self):
        self.fini = False
        self.avatar.emotion_fin = time.time() + 4
        self.avatar.apres = self.routine_apres
        self.avatar.changer_etat('veille')
        if self.cfg['mains_libres'] and self.oreille.ok:
            Clock.schedule_once(lambda dt: self.ecouter() if self.avatar.etat == 'veille' else None, 2.5)

    def _erreur(self, jid, msg, dt):
        if jid != self.jeton_id:
            return
        self._annuler_tampon()
        if self.historique and self.historique[-1]['role'] == 'user':
            self.historique.pop()
        self.bulle.maj("Je n'arrive pas à joindre mon cerveau (%s).\nDétail : %s" % (self.cfg['url'], msg))
        self.avatar.changer_etat('erreur')
        Clock.schedule_once(lambda dt: self.avatar.changer_etat('veille') if self.avatar.etat == 'erreur' else None, 6)


if __name__ == '__main__':
    PipouApp().run()
