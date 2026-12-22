"""Which language something is in, by its small words: the person's sentence, and each one of the answer before it is said.
It is at once and on this computer; in doubt (a name, "ok"), the one that was being spoken."""

import re

# The small words that say it: those that nearly every sentence has, and those of an order, a question or a date
WORDS = {name: frozenset(words.split()) for name, words in {
    "es": "el la los las un una unos unas de del al en con por para y o que qué es son está están estoy hay ha he has han no sí se me te le lo mi tu su "
          "como cómo cuál cuándo cuánto cuánta cuántos dónde quién este esta esto ese esa eso muy más pero porque si ya también hoy mañana ahora "
          "puedes puedo quiero tengo tienes tiene pon abre dime hola gracias hecho listo recuérdame recuerda apunta apúntame busca sube baja quita cierra minutos horas hora día lunes martes miércoles jueves viernes sábado domingo",
    "en": "sorry cant cannot im hey go the a an of to in on at for with and or that this these those is are am was were be been it its he she they we you i my your his her our "
          "not no yes do does did don what which who when where why how can could will would should have has had there here if but so some any just "
          "up down me them let please about from by as today tomorrow now open turn tell hello hi thanks done remind remember search close minutes hours hour day monday tuesday wednesday thursday friday saturday sunday",
    "fr": "le la les un une des du de au aux en dans avec pour par sur et ou où que qui quoi est sont suis es il elle on nous vous je tu ce cet cette ces "
          "mon ma mes ton ta tes son sa ses ne pas non oui si mais plus très y a ai as ont fait être avoir quel quelle quand comment pourquoi "
          "combien peux veux dois demain maintenant ouvre mets dis bonjour merci voilà c j l d qu n rappelle note cherche monte baisse ferme minutes heures heure jour lundi mardi mercredi jeudi vendredi samedi dimanche",
    "de": "der die das den dem des ein eine einen einem einer und oder aber ist sind bin bist war hat habe hast haben wird werden kann kannst können "
          "ich du er sie es wir ihr mich mir dich dir mein meine dein deine sein nicht kein keine ja nein zu zum zur von vom mit für auf in im an am "
          "bei nach aus wie was wer wann wo warum welche wenn dass auch noch schon sehr heute morgen jetzt bitte öffne mach hallo danke erinnere notiere suche schließe minuten stunden uhr tag montag dienstag mittwoch donnerstag freitag samstag sonntag",
    "it": "il lo la i gli le un uno una di del dello della dei degli delle al alla ai alle nel nella in con per su da dal dalla e o che chi è sono sei "
          "ho hai ha abbiamo hanno non sì mi ti si ci vi mio mia tuo tua suo sua questo questa quello quella come cosa quale quando quanto quanta dove "
          "perché se ma più molto anche già oggi domani adesso ora puoi posso voglio apri metti dimmi ciao grazie fatto c l d ricordami ricorda segna cerca alza abbassa chiudi minuti ore ora giorno lunedì martedì mercoledì giovedì venerdì sabato domenica",
    "pt": "o a os as um uma uns umas de do da dos das no na nos nas em com por para pelo pela e ou que é são está estão estou sou tem tenho há não sim "
          "se me te lhe meu minha teu tua seu sua este esta isto esse essa isso como qual quando quanto quantos onde quem porque mas mais muito "
          "também já hoje amanhã agora ao à podes pode posso quero vai abre põe diz olá obrigado obrigada feito lembra lembre anota procura aumenta baixa fecha minutos horas hora dia segunda terça quarta quinta sexta sábado domingo",
}.items()}
SIGNS = {"es": "ñ¿¡", "pt": "ãõ", "de": "ß"}      # letters and signs that no other of them has
QUOTED = re.compile(r'"[^"]*"|«[^»]*»|“[^”]*”')     # somebody else's words, in whatever language
SURE = 2                                       # how many of them it takes, and how many more than the one before


def spoken(text: str, before: str) -> str:
    """The language of this text; `before`, unless it is clearly another one."""
    text = QUOTED.sub(" ", text).casefold()
    said = re.findall(r"[^\W\d_]+", text)
    scores = {name: len(words.intersection(said)) + SURE * any(sign in text for sign in SIGNS.get(name, "")) for name, words in WORDS.items()}
    first, second = sorted(scores, key=scores.get, reverse=True)[:2]
    best = scores[first]
    if best < SURE or best == scores[second] or best * 4 < len(set(said)) or best < scores.get(before, 0) + SURE:
        return before
    return first
