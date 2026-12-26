# Painéis GDF na sua Porta

Dois painéis para a sala da Governadora, mesmo visual do Painel de Obras. O link do Vercel abre no painel principal (Ações Sociais); o de Cobertura fica a um clique, pelo botão no cabeçalho.

Autoria: Adacto Artur Dornas de Oliveira — SEGOV.

## Os dois painéis

- **`index.html` — Painel de Ações Sociais (principal).** Volume absoluto de atendimentos por órgão, do maior para o menor. Grandes números no topo, atendimentos por região, e o detalhe de cada órgão por RA ao clicar. Bloco à parte de "métricas de unidade própria" (bem-estar animal, zeladoria), que não entram no total de atendimentos a pessoas.
- **`cobertura.html` — Painel de Cobertura / Prestação de Contas (secundário, em `/cobertura`).** Mostra, por RA, o que cada órgão entregou — com o relatório abrível, a data e a fonte.

Cada painel tem um botão no cabeçalho para o outro.

## Relatórios consolidados por RA

Um PDF por Região Administrativa, na pasta `relatorios/` — só das RAs que tiveram
atendimento (edições só de obras ficam fora) e só com os órgãos que participaram de cada uma.
O modelo tem a estrutura do Relatório de Gestão, no visual dos painéis: capa com os números, apresentação com panorama geral,
quadro-resumo por órgão e uma seção por órgão com o que foi feito.

O detalhamento de cada órgão (serviços, quantidades, observações) não vem do painel: foi lido
nos relatórios do Drive e revisado à mão, e fica em `detalhes_ra/<P0xx>/NNN.json`. Só entra no
PDF a edição cujo `_edicao.json` tem `"revisado": true` — hoje, **só Ceilândia (P006)**. As
demais RAs saem sem o detalhamento até serem lidas e revisadas. Os nomes por extenso dos órgãos
estão em `orgaos_nomes.json`; órgão sem nome ali aparece pela sigla.

```bash
pip install pypdf                     # só na 1ª vez; precisa também de Chrome/Chromium
python3 gerar_relatorios_ra.py        # todas as RAs com atendimento
python3 gerar_relatorios_ra.py P011   # só uma
```

O gerador não lê a planilha: usa os retratos já embutidos em `index.html` e `cobertura.html`,
então os números batem com o painel publicado. Rode depois dos dois geradores dos painéis.
O modelo visual é o `template_relatorio_ra.html` (Manual da Marca GDF 2026, mesmo padrão dos
painéis). **Não entra na atualização automática**: os PDFs só mudam quando o gerador é rodado.

## De onde vêm os dados

Da planilha **Monitoramento GDF na Sua Porta**, nas abas que o **Apps Script mantém vivas** varrendo o Google Drive:

- **Ações Sociais:** matriz órgão × RA = total de atendimentos. Os números saem **de dentro dos relatórios de cada órgão** (links da aba Entregues), somando as sub-áreas — o método validado com a SES (SAIS+SUSAM+SVS). A aba `ACOES_SOCIAIS` **já existe na planilha e é ela que o gerador lê**; o `ACOES_SOCIAIS_modelo.xlsx` local ficou como fallback, usado só se a aba sumir.
- **Cobertura:** abas `Resumo`, `Painel`, `Entregues`, `CONFIG`. A aba `INDICADORES` **não é usada**.

> Os números de Ações Sociais são um **levantamento-rascunho**, sem auditoria dos órgãos. Ressalvas em `ACOES_SOCIAIS_levantamento_NOTAS.md`.

### RA nova entra sem mexer em código

O gerador descobre as RAs pelo cabeçalho da matriz: **toda coluna no padrão `P0dd NOME` vira
uma RA no painel**. Para uma edição nova aparecer, basta criar a coluna na aba `ACOES_SOCIAIS`
e preencher os números.

> ⚠️ **`EDICOES_OCULTAS` (Apps Script) não afeta estes números.** Ela desliga a edição na
> varredura do Drive, o que esvazia `Entregues`/`Painel`/`Pendentes` — logo atinge o painel de
> **Cobertura** e o *link* do relatório de cada órgão, não o total de atendimentos. Uma RA pode
> aparecer no painel de Ações Sociais mesmo com a varredura desligada para ela.

Enquanto a coluna não existe, o **`ACOES_SOCIAIS_extra.csv`** faz a ponte: o gerador lê dele as
edições já apuradas que ainda não estão na aba, e **ignora sozinho** (com aviso no console) qualquer
edição que já tenha coluna na planilha — a aba sempre manda. É um arquivo temporário: quando os
números entrarem na planilha, apague.

Caso concreto em aberto: **P011 Cidade Estrutural** (edição de 27 a 31/07/2026) — 17 órgãos
entregaram no Drive e os relatórios já foram apurados (**15.224 atendimentos em 11 órgãos**), mas a
RA segue oculta na varredura e sem coluna na matriz. A apuração órgão a órgão, o método e as
ressalvas estão em `P011_ENTREGAS_CIDADE_ESTRUTURAL.md`.

## Arquivos

- `index.html` / `cobertura.html` — os painéis (snapshot embutido, funcionam offline).
- `template_social.html` / `template.html` — moldes dos geradores (não publicar sozinhos).
- `gerar_painel_social.py` — regrava o `index.html` (Ações Sociais).
- `gerar_painel_acoes.py` — regrava o `cobertura.html` (Cobertura).
- `gerar_relatorios_ra.py` / `template_relatorio_ra.html` — gerador e modelo dos relatórios por RA (`relatorios/*.pdf`).
- `ACOES_SOCIAIS_modelo.xlsx` — matriz de atendimentos (fallback, se a aba sumir).
- `ACOES_SOCIAIS_extra.csv` — ponte temporária para edição apurada mas ainda sem coluna na aba.
- `vercel.json` — configuração de publicação (`cleanUrls`, então `/cobertura` funciona).

## Como atualizar (snapshot + republicar)

```bash
pip install openpyxl            # só na 1ª vez
python3 gerar_painel_social.py  # regrava index.html (Ações Sociais)
python3 gerar_painel_acoes.py   # regrava cobertura.html (Cobertura)
```

Em máquina sem acesso ao `docs.google.com`, baixe a planilha como `.xlsx` e aponte para ela:

```bash
PLANILHA_LOCAL=/caminho/planilha.xlsx python3 gerar_painel_social.py
```

Depois `git push` — o Vercel republica sozinho a cada push.

## Atualização automática

Isto roda sozinho desde 18/08/2026 — o passo manual acima virou exceção, para quando
você quiser publicar na hora.

```
Drive  --(Apps Script, gatilho diário 7h)-->  planilha  --(GitHub Action, 7h30)-->  painéis
```

O workflow `.github/workflows/atualizar-paineis.yml` roda os dois geradores todo dia às
7h30 de Brasília — meia hora depois do gatilho do Apps Script, para a varredura do Drive
já ter reescrito as abas — e só commita se algum número mudou. Dá para disparar à mão
pela aba **Actions → Atualizar painéis → Run workflow**.

> ⚠️ **O workflow depende da planilha continuar acessível por link.** Ele baixa o `.xlsx`
> pela URL de export, sem autenticação. "Qualquer pessoa com o link: **leitor**" basta e é
> o recomendado. Se a planilha for para **Restrito**, o workflow quebra — e o sintoma será
> o painel parar de atualizar em silêncio, com a planilha em dia.
