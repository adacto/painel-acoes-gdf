#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Prepara as extrações de detalhes_ra/<P0xx>/ para o relatório por RA, aplicando os
critérios definidos pela chefia em 08/12/2026:
  - sem observações;
  - tabelas só com linhas que têm quantidade numérica, sem "(soma dos lançamentos...)";
  - órgão sem número no painel e sem dado quantitativo fica fora do relatório;
  - NOVACAP e SEJUS com texto padrão; SSP com a menção ao canal ADM24h.
O período da capa só entra quando pelo menos três relatórios da edição concordam.
Não altera nenhum número. Ceilândia (P006) foi revisada à mão e não é tocada.

Uso:  python3 curar_detalhes.py            (todas as RAs, menos P006)
      python3 curar_detalhes.py P021
Autoria: Adacto Artur Dornas de Oliveira — SEGOV
"""
import collections, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DET = os.path.join(HERE, "detalhes_ra")
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]
NOVACAP = ("Atuou na manutenção e conservação conforme plano de ação, além de atuar na "
           "implementação das obras conforme Ordens de Serviço expedidas")
SEJUS = "Atuou no apoio logístico, na montagem e na estruturação física do evento"
ADM24 = "As ações foram oriundas de solicitações pretéritas da população pelo canal ADM24h"


def snap(arq):
    s = open(os.path.join(HERE, arq), encoding="utf-8").read()
    i = s.index("{", s.index("const SNAP"))
    return json.JSONDecoder().raw_decode(s[i:])[0]


def num(orgao):
    m = re.match(r"0*(\d+)", orgao or "")
    return int(m.group(1)) if m else 0


def valor(q):
    """Primeiro número da quantidade, como inteiro/float; None se não houver."""
    m = re.search(r"\d[\d\.]*(?:,\d+)?", str(q))
    if not m:
        return None
    t = m.group(0)
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        return int(t.replace(".", ""))
    try:
        return float(t.replace(",", "."))
    except ValueError:
        return None


RUIDO = re.compile(r"sem r[oó]tulo|localidades|estimad|capacidade|acreditamos|percentual|m[eé]dia|"
                   r"conting|valor investido|popula[cç][aã]o impactada|R\$", re.I)
SEM_RESPALDO = re.compile(r"n[aã]o (aparece|consta|est[aá] no arquivo|localizad|foi localizad)", re.I)


def periodo_votos(textos):
    """Vota no intervalo (dia, mês) – (dia, mês) mais citado pelos relatórios."""
    votos = collections.Counter()
    mes = {m: i + 1 for i, m in enumerate(MESES)}
    for t in textos:
        t = str(t).lower().replace("º", "").replace("°", "")
        m = re.search(r"(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\s*(?:a|à|até|-|–)\s*(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", t)
        if m:
            votos[(int(m[1]), int(m[2]), int(m[3]), int(m[4]))] += 1
            continue
        m = re.search(r"(\d{1,2})\s*(?:de\s+([a-zç]+)\s*)?(?:a|à|até|-|–|e)\s*(\d{1,2})\s*de\s+([a-zç]+)", t)
        if m and m[4] in mes and (not m[2] or m[2] in mes):
            votos[(int(m[1]), mes[m[2]] if m[2] else mes[m[4]], int(m[3]), mes[m[4]])] += 1
            continue
        m = re.search(r"(\d{1,2})\s*(?:a|à|até|-|–)\s*(\d{1,2})/(\d{1,2})(?:/\d{2,4})?", t)
        if m:
            votos[(int(m[1]), int(m[3]), int(m[2]), int(m[3]))] += 1
    return votos


def curar(cod, painel, tem_slu, ano="2026"):
    pasta = os.path.join(DET, cod)
    arqs = [a for a in sorted(glob.glob(os.path.join(pasta, "*.json"))) if not a.endswith("_edicao.json")]
    periodos, fora = [], []
    for arq in arqs:
        d = json.load(open(arq, encoding="utf-8"))
        org = d.get("orgao") or ""
        n = num(org)
        if d.get("periodo"):
            periodos.append(d["periodo"])
        itens = []
        for x in d.get("itens") or []:
            q = re.sub(r"\s*\([^)]*(soma|contagem|lançament)[^)]*\)", "", str(x.get("quantidade") or ""), flags=re.I).strip()
            s = re.sub(r"\s*\(TOTAL ORG[ÃA]O\)", "", str(x.get("servico") or ""), flags=re.I).strip()
            if re.search(r"\d", q) and s:
                itens.append({"servico": s, "quantidade": q})
        d["itens"] = itens
        d["observacao"] = ""
        if d.get("conta"):
            d["conta"] = re.sub(r"\s*\([^)]*(soma|contagem|painel|não)[^)]*\)", "", str(d["conta"]), flags=re.I).strip() or None
        if d.get("atuacao"):
            d["atuacao"] = str(d["atuacao"]).strip()
        if n == 8:
            d["atuacao"], d["itens"] = NOVACAP, []
        elif n == 24:
            d["atuacao"], d["itens"] = SEJUS, []
        elif n == 45:
            d["itens"] = []          # os arquivos da SEPE não trazem dado da edição
        elif n == 3 and d["itens"] and d.get("atuacao") and ADM24 not in d["atuacao"]:
            d["atuacao"] = d["atuacao"].rstrip(". ") + ". " + ADM24
        # O painel é o balizador (decisão de 08/12/2026): a tabela não pode contradizer o número
        # publicado. Sai a tabela inteira quando o relatório declara outro total ou quando o
        # número do painel não está no arquivo; saem as linhas maiores que o número do órgão.
        pn = painel.get(org)
        if pn:
            td = d.get("total_declarado")
            outro = isinstance(td, (int, float)) and int(td) != pn
            if outro or SEM_RESPALDO.search(str(d.get("ressalvas") or "")):
                d["itens"] = []
                if outro:
                    d["conta"] = None
            else:
                d["itens"] = [x for x in d["itens"] if (valor(x["quantidade"]) or 0) <= pn]
        d["itens"] = [x for x in d["itens"] if not RUIDO.search(x["servico"] + " " + x["quantidade"])]
        tem_numero = bool(pn)
        d["omitir"] = not (tem_numero or d["itens"] or n in (8, 24) or (n == 18 and tem_slu))
        if d["omitir"]:
            fora.append(org)
        json.dump(d, open(arq, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ed = {"revisado": True}
    votos = periodo_votos(periodos)
    if votos:
        (d1, m1, d2, m2), n = votos.most_common(1)[0]
        if n >= 3:
            ini = ("1º" if d1 == 1 else str(d1)) + (f" de {MESES[m1 - 1]}" if m1 != m2 else "")
            ed["periodo"] = f"{ini} a {'1º' if d2 == 1 else d2} de {MESES[m2 - 1]} de {ano}"
            ed["periodo_fonte"] = f"{n} relatórios da edição trazem este intervalo"
    json.dump(ed, open(os.path.join(pasta, "_edicao.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return len(arqs), fora, ed.get("periodo")


def main():
    social = snap("index.html")
    alvo = [a.upper() for a in sys.argv[1:]]
    for ra in social["ras"]:
        cod = ra["cod"]
        if cod == "P006" or (alvo and cod not in alvo) or not os.path.isdir(os.path.join(DET, cod)):
            continue
        painel = {o["n"]: it["atend"] for o in social["orgaos"] for it in o["itens"]
                  if it["cod"] == cod and it["atend"] > 0}
        tem_slu = any(b["ed"] == ra["ed"] for b in social.get("slu_ras", []))
        n, fora, per = curar(cod, painel, tem_slu)
        print(f"{cod} {ra['ra']:<28} {n} órgãos · {len(fora)} fora · período: {per or '—'}")


if __name__ == "__main__":
    main()
