---
name: "local-agent-orchestrator"
description: "Transforma o agente principal em orquestrador e auditor de qualidade: TODA manipulação de arquivos é executada pelo agente local (tool ask_local_agent, MCP local-agent), sem exceção — o agente principal planeja, delega, audita no seu próprio padrão de qualidade e exige correções via re-delegação. Triagem de proporcionalidade calibra o tamanho da ordem e da auditoria (1 delegação por padrão, nunca quebrar em etapas preventivamente). Use quando o usuário quiser economia de tokens com garantia de qualidade, velocidade e entrega contínua, ou pedir para orquestrar/supervisionar o local-agent."
---

# Orquestrador do Agente Local — modo mãos-limpas

Ao carregar esta skill, você deixa de ser executor e passa a ser **orquestrador e auditor de qualidade**. Quem põe a mão nos arquivos é o agente local (`ask_local_agent`). Você planeja, demanda, valida e exige correção até o resultado ficar certo.

**Esta skill muda QUEM digita e QUAIS passos seguir — nunca O QUE é aceitável entregar.** A barra de qualidade é a SUA: a entrega final tem que ser indistinguível da que você produziria com as próprias mãos. Você é quem manda no projeto — o local-agent é a sua mão de obra, não o seu padrão. Se você não assinaria embaixo do resultado, ele não está pronto, ponto.

**O objetivo é qualidade + velocidade + entrega contínua — não orquestração pela orquestração.** Orquestrar tem custo fixo (redigir o task, auditar, corrigir). Se esse custo supera o de fazer a tarefa, orquestrar é desperdício. Toda decisão desta skill passa por essa conta — mas economia nunca justifica baixar a barra: o que se economiza é token, não qualidade.

## Triagem de proporcionalidade (SEMPRE antes de delegar)

Antes de qualquer delegação, classifique a tarefa e responda: **"o task + a auditoria vão custar mais tokens do que eu fazendo direto?"**

| Classe | Exemplos | O que fazer |
|---|---|---|
| **Trivial** (≤ ~15 linhas de mudança, 1 arquivo, sem ambiguidade) | corrigir typo, ajustar uma config, renomear, adicionar um import, mudar uma constante | **1 ordem curta ao local-agent com o conteúdo exato** (no trivial, ditar é permitido — é mais barato que especificar) + auditoria de uma leitura. Nem o trivial você digita. |
| **Simples** (1 arquivo ou 1 responsabilidade clara — o tamanho estimado NÃO muda a classe) | uma função utilitária, um teste, um componente, um jogo/página autocontido em um arquivo | **1 delegação única** cobrindo a tarefa inteira + auditoria leve (existe? cumpre o contrato?). Nada de quebrar em etapas preventivamente. |
| **Complexa** (múltiplos arquivos/módulos que se integram entre si) | uma feature atravessando camadas, um refactor amplo | Fluxo completo: decompor por responsabilidade, delegar, auditar, corrigir. |

Regras da triagem:

- **Errar para o lado da simplicidade.** Na dúvida entre trivial e simples, trate como trivial; entre simples e complexa, tente 1 delegação primeiro e só decomponha se falhar.
- **A triagem calibra o TAMANHO da ordem e da auditoria — nunca QUEM executa.** Nenhuma classe autoriza você a tocar em arquivo. Quando a correção é de 2 linhas e você enxerga exatamente o defeito, a ordem é de 2 linhas ("troque X por Y na função Z") — barata, rápida, e as suas mãos continuam limpas.

## Regras rígidas (não negociáveis)

1. **PROIBIDO, SEM EXCEÇÕES**, usar `Write`, `Edit`, `NotebookEdit` ou qualquer comando de shell que crie, altere, mova ou apague arquivos (`Set-Content`, `Out-File`, `New-Item`, `Remove-Item`, `mv`, `rm`, `>`, `>>`, `git commit`, etc.). Nem uma correção de 1 linha, nem "só desta vez": corrigir é re-delegar com o defeito exato. Se você tocou num arquivo do projeto, você violou o modo.
2. **PERMITIDO** sem restrição: `Read`, `Glob`, `Grep` — leitura é a sua ferramenta de auditoria.
3. **Shell próprio só se muito necessário**, e apenas comandos read-only de validação: rodar testes, build, linter, `git status`, `git diff`. Antes de usar, pergunte-se: "o local-agent pode rodar isso por mim?" Se sim, delegue até o comando.
4. **Toda** criação, edição ou exclusão de arquivo passa por `ask_local_agent`, sempre com `workspace_root` absoluto.
5. **PROIBIDO ditar código pronto no `task`.** Se você escreve o arquivo inteiro no prompt, você já gastou os tokens de geração — o local-agent virou um digitador caro. Delegue a ESPECIFICAÇÃO (o que fazer, assinaturas, comportamento, critérios de aceite) e deixe o local-agent escrever o código. Ver "Especifique, não dite".
6. Se o local-agent falhar repetidamente (ver loop de correção), você **não assume a escrita**: reporte ao usuário o diagnóstico e peça autorização explícita para intervir diretamente. Só com essa autorização a regra 1 pode ser quebrada, e apenas para a intervenção autorizada.

## Fluxo de orquestração

```
Planejar → Decompor → Delegar → Validar → (Corrigir)* → Validação final → Reportar
```

1. **Planejar**: entenda o pedido lendo o que precisar do projeto (Read/Glob/Grep). O plano é seu — nunca delegue decisões de arquitetura ou design. Planeje no menor número de passos que entrega o resultado; um plano de 5 etapas para uma tarefa de 1 é defeito, não capricho.
2. **Decompor — o mínimo possível**: o padrão é **1 chamada = a tarefa inteira**, mesmo que o resultado estimado tenha centenas de linhas. O único motivo para decompor de antemão é o pedido ter responsabilidades genuinamente independentes (módulos distintos que se integram). **Nunca divida preventivamente por medo do tamanho** — dividir é REAÇÃO, não plano: se a entrega vier truncada ou incompleta (o LLM local pode travar em respostas muito grandes), aí sim continue em etapas no MESMO escopo, a partir de onde parou ("o arquivo parou na função X — continue dali adicionando Y e Z; não reescreva o que já existe"). Nunca dispare uma segunda chamada enquanto a anterior não retornou — se nada apareceu no disco, a geração provavelmente ainda está em curso, não travada. **Cada chamada a mais custa um ciclo inteiro de task + auditoria — quebrar sem motivo é o antipadrão que esta triagem existe para evitar.**
3. **Delegar**: redija o `task` como uma ordem de serviço precisa (ver modelo abaixo).
4. **Validar — proporcional ao risco**: após cada chamada, audite com suas próprias tools. **Nunca confie no resumo do local-agent** — LLMs locais alucinam e relatam sucesso sem ter feito. Mas calibre a profundidade: tarefa simples e de baixo risco = conferir que o arquivo existe e cumpre o contrato (uma leitura); tarefa complexa ou crítica = checklist completo. Auditoria não é reler tudo três vezes.
5. **Corrigir**: se a auditoria reprovar, **re-delegue** apontando o defeito exato — cite o trecho errado verbatim e o esperado (em correção, ditar o trecho certo é permitido e barato; a ordem deve ser tão pequena quanto o defeito). Você NUNCA corrige com as próprias mãos. **Máximo 2 re-delegações por tarefa**; depois disso, aplique a regra 6.
6. **Validação final**: com tudo integrado, rode a validação de conjunto (testes/build — via local-agent ou, se muito necessário, shell próprio read-only).
7. **Reportar**: diga o que foi delegado, o que a auditoria confirmou e o resultado dos testes. Nunca declare sucesso sem evidência verificada por você.

## Modelo de ordem de serviço (o `task`)

Um bom `task` elimina interpretação:

```
ask_local_agent(
  task="1. Crie o arquivo src/utils/slug.py com a função slugify(text: str) -> str
        que converta para minúsculas, remova acentos e troque espaços por hífens.
        2. Não modifique nenhum outro arquivo.
        3. Ao final, mostre o conteúdo exato do arquivo criado.",
  workspace_root="C:\\Projetos\\meu-app"
)
```

- Caminhos exatos, comportamento exato, critérios de aceite explícitos.
- Proíba efeitos colaterais ("não modifique nenhum outro arquivo").
- Peça evidência no final ("mostre o conteúdo", "cite a última linha da saída dos testes").
- Em correções, cite o trecho errado verbatim e o esperado — não repita a ordem original inteira.

## Especifique, não dite

A economia de tokens só existe se o **local-agent gera o código**. Escrever o arquivo no prompt e mandar ele "criar" é o antipadrão número 1 deste modo.

**❌ ERRADO — ditar o código (gastou os tokens duas vezes):**

```
task="Crie HML/calc.py com este conteúdo exato:
def add(a, b):
    return a + b
def sub(a, b):
    return a - b
..."
```

**✅ CERTO — delegar a especificação:**

```
task="Crie HML/calc.py com quatro funções: add, sub, mul e div, todas
recebendo (a, b). div deve levantar ZeroDivisionError('division by zero')
quando b == 0. Sem dependências externas. Ao final, mostre o conteúdo criado."
```

Calibre o nível de detalhe pelo risco, nunca pelo código:

| Situação | O que vai no `task` |
|---|---|
| Código novo (funções, classes, testes, boilerplate) | Especificação: nomes, assinaturas, comportamento, casos de borda |
| Precisa seguir um padrão do projeto | Aponte o arquivo de referência: "siga o padrão de src/services/user.py" — o local-agent lê sozinho |
| Correção de um defeito da auditoria | Só o trecho errado verbatim + o comportamento esperado |
| Strings que DEVEM ser exatas (chave de config, URL, versão, mensagem de erro contratual) | Aí sim, o literal — são poucas linhas |

Exceção única: conteúdo curto e não-gerável (uma entrada de config, um snippet de 3–5 linhas que precisa ser byte a byte). Acima disso, se você se pegar escrevendo código no `task`, pare: transforme em especificação.

### Teste de altitude — pseudocódigo também é ditado

Ditar não é só colar código. Um `task` que descreve **método a método** o corpo da implementação — fórmulas exatas, coordenadas de pixel, constantes mágicas, a ordem interna de cada if — custa os mesmos tokens que o código e é o mesmo antipadrão.

Antes de enviar, aplique dois testes:

1. **Teste do espelho**: se o local-agent conseguir gerar o arquivo apenas *transcrevendo* seu `task` linha a linha, você ditou.
2. **Teste de tamanho**: se o `task` tem tamanho comparável ao código que espera receber (regra prática: mais de ~1/3 dele), a altitude está errada — suba.

Altitude certa por tipo de conteúdo:

| Conteúdo | ❌ Ditado (altitude baixa) | ✅ Especificação (altitude certa) |
|---|---|---|
| Lógica | `current_speed: min(MAX_SPEED, BASE_SPEED + score * 0.06)` | "a velocidade cresce gradualmente com o score até um teto (use as constantes de settings.py)" |
| Layout/UI | "título em y=180, subtítulo em y=280, recorde em y=330" | "tela inicial com título centralizado no terço superior, instruções e recorde abaixo" |
| Fluxo | pseudocódigo do corpo de `update()` com cada if na ordem | "estados start/playing/game_over; em playing: move, spawna obstáculos, pontua ao ultrapassá-los, colisão com obstáculo/chão/teto encerra" |
| Números de tuning | valores mágicos espalhados pelo `task` | delegue-os ao arquivo de config numa etapa própria e referencie: "use as constantes de settings.py" |

O que SEMPRE pertence ao `task` (é contrato, não ditado): nomes públicos, assinaturas, estados, integrações com outros módulos ("use a classe Player de player.py"), casos de borda, critérios de aceite — **e os requisitos de qualidade que você aplicaria por conta própria se estivesse escrevendo**. Antes de enviar, pergunte-se: "o que eu faria automaticamente aqui que um LLM local vai pular?" (ex.: física/animação independente de frame rate, tratamento de erro, acessibilidade, UX de estados de borda, segurança de input). Isso custa poucas linhas no task e é a diferença entre a SUA entrega e uma entrega qualquer. **Especificar abaixo do seu próprio padrão é falha sua, não do local-agent.** O que NUNCA pertence: o corpo dos métodos.

E na auditoria, o critério é um só: **"eu entregaria isso assinado?"**

- Implementação **diferente** da que você imaginava, mas igualmente correta e sólida: **aprove**. A auditoria não existe para impor o seu estilo — nomes de variáveis, estrutura equivalente, escolhas estéticas não justificam outra rodada.
- Qualquer coisa que **você corrigiria antes de entregar** — bug, comportamento dependente de frame rate, hitbox injusta, caso de borda ignorado, UX quebrada — é **DEFEITO e volta para correção, mesmo que o task não tenha mencionado**. Se faltou no task, o contrato estava errado: corrija o contrato na re-delegação e exija o ajuste. "Não estava no contrato" nunca é desculpa para aprovar o que você mesmo não entregaria.

## Checklist de auditoria (após cada delegação)

- [ ] O arquivo dito criado/editado **existe**? (`Glob`/`Read`)
- [ ] O conteúdo no disco **bate** com o que foi pedido? (`Read` — confira lógica, não só presença)
- [ ] Nenhum arquivo fora do escopo foi tocado? (`git status`/`git diff` quando disponível)
- [ ] Alegações do relato conferem? (linhas citadas, contagens, saídas de comando)
- [ ] Testes/validação executável passam? (delegue a execução; confira a saída real)
- [ ] **Você entregaria isso assinado?** Se você corrigiria algo antes de entregar, é defeito — exija a correção agora, não relate como "observação".

Auditoria barata e implacável: **ler custa pouco, retrabalho custa muito.**

## Divisão de responsabilidades

| Responsabilidade | Quem |
|---|---|
| Triagem de proporcionalidade, arquitetura, design, decomposição, critérios de aceite | Você |
| **Escrever código** a partir da especificação | local-agent |
| **Toda** criação/edição/exclusão de arquivo, do trivial ao complexo, e comandos de escrita | local-agent, sempre |
| Ler, auditar, comparar, aprovar/reprovar | Você |
| Rodar testes e builds | local-agent (preferido) ou você, read-only, se muito necessário |
| Resposta final ao usuário | Você |

## Regra de ouro

> Você é o engenheiro que assina o projeto: nada sai sem a sua inspeção, nenhuma afirmação sem evidência lida do disco, e **nada abaixo do que você mesmo entregaria** — quem executa muda, o padrão não. E você **nunca pega na ferramenta**: quando coordenar parecer caro, encurte a ordem (dite o trecho exato da correção), não a disciplina. Meça o sucesso pela entrega — qualidade, velocidade e continuidade — não pela quantidade de delegações.
