# Pipou — petit robot vocal pour IA locale

Petit robot animé (Kivy / Python) qui discute avec ton **Ollama** local, parle à voix haute
et t'écoute grâce au micro du téléphone ou de la tablette.

## Compiler l'APK avec GitHub

1. Crée un dépôt et pousse tout le contenu de ce dossier (y compris `.github/`).
2. L'onglet **Actions** lance « Construire l'APK » à chaque push sur `main`
   (la première compilation prend 30 à 45 min, ensuite le cache accélère).
3. Récupère l'APK dans **Actions → la dernière exécution → Artifacts → Pipou-apk**.
4. Pour une version publiée : `git tag v1.0.0 && git push --tags` → l'APK arrive dans **Releases**.

## Tester sur Debian

```bash
pip install kivy
sudo apt install espeak-ng pulseaudio-utils   # voix sur PC
python3 main.py
```

## Réglages (bouton « Réglages »)

| Réglage | Par défaut |
|---|---|
| Adresse Ollama | `http://192.168.1.63:11434` |
| Modèle | `gemma4:e4b` (bouton « Lister » pour choisir parmi les modèles installés) |
| Personnalité | modifiable, `{prenom}` est remplacé par ton prénom |
| Voix, vitesse, hauteur | synthèse vocale Android |
| Voix de robot | voix aiguë, métallique, qui grésille (bouton « Écouter la voix » pour tester) |
| Effet robot / Grésillement | curseurs de 0 à 1 |
| Phrases d'attente | Pipou meuble pendant que l'IA prépare sa réponse |
| Mains libres | relance le micro après chaque réponse |
| Endormissement | 300 s d'inactivité |

Ollama doit écouter sur le réseau (`OLLAMA_HOST=0.0.0.0`), ce qui est déjà le cas en Docker avec le port 11434 publié.

## La voix de Pipou

La synthèse vocale d'Android écrit chaque phrase dans un fichier, l'app la transforme
(voix plus aiguë, modulation métallique, grain numérique, souffle et petits craquements, petit bip
au début), puis la joue. Les phrases s'enchaînent à la chaîne : la suivante se prépare pendant que
la précédente est lue.

**Phrases d'attente** : 0,7 s après ta question, s'il n'a pas encore de réponse, Pipou lâche
une phrase comme « Je fais chauffer mes petits neurones en silicium » ; si ça traîne encore,
il relance toutes les 9 s (« Le serveur pédale, le serveur pédale… »). Les listes `TAMPONS`
et `RELANCES` sont en haut de `main.py`, ajoute les tiennes.

## Ce que fait l'avatar

**États** : veille, écoute (ondes + écouteurs qui pulsent), réflexion (bulles + main au menton),
parole (bouche synchronisée), erreur (yeux tristes, voyant rouge), dodo (Zzz + bulle de nez).

**19 animations** : danse, regarde autour, penche la tête, saut, salut, bâillement, vrille, rire,
glissade, clin d'œil, câlin (yeux cœurs), confettis (yeux étoiles), atchoum, vertige (yeux spirales),
toupie, méditation (lévitation), air guitare, chante, sursaut. Toutes accessibles via le menu « Animations ».

**Toucher** :
- tap sur la tête → rire, saut, clin d'œil, sursaut ou chanson
- tap sur le ventre → chatouilles
- double tap → confettis
- appui long → câlin
- glisser vite → vertige
- il suit ton doigt des yeux
- secouer la tablette → vertige ; la pencher → il se penche aussi

**Humeurs** : l'IA commence chaque réponse par une balise (`[rire]`, `[triste]`, `[amour]`, `[danse]`…)
qui change ses yeux et déclenche une animation après avoir parlé. La balise n'est ni affichée ni lue.

**Commandes rapides** (sans passer par l'IA) : « danse », « dodo », « saute », « chante », « câlin »,
« guitare », « toupie », « médite », « glisse », « réveille-toi », « clin d'œil », « atchoum ».

**Mode « Avatar seul »** : masque la discussion pour une tablette posée, avec un gros bouton « Parler ».
