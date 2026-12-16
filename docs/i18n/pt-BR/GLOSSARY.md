# 📖 SDD-Parallel — Glossário do Domínio (Linguagem Ubíqua)

<p align="center">
  <b>🌐 Idioma:</b>
  <a href="../../../GLOSSARY.md">English</a> |
  <a href="../zh-CN/GLOSSARY.md">简体中文</a> |
  <a href="../es/GLOSSARY.md">Español</a> |
  <b>Português (BR)</b> |
  <a href="../ja/GLOSSARY.md">日本語</a> |
  <a href="../ko/GLOSSARY.md">한국어</a> |
  <a href="../ru/GLOSSARY.md">Русский</a>
</p>

Um agendador determinístico de ondas paralelas, provisionador de slots de workspace isolados e portão de merge com barreira para Desenvolvimento Orientado a Especificações (SDD). O núcleo do `sdd-parallel` (doravante referido como *o núcleo*) opera sem chamadas a modelos de linguagem e traduz artefatos externos de especificação em cronogramas paralelos livres de conflitos, protegidos contra colisões semânticas de segunda ordem.

---

## Vocabulário do Domínio (Language)

### 1. Unidades de Trabalho e Artefatos SDD

**SDD Kit**:
Uma metodologia externa de especificação que gerencia o roadmap, os contratos de design e os artefatos de tarefas de um repositório em seu formato nativo. Quando múltiplos **SDD Kit** coexistem em um repositório, o núcleo ativa um **SDD Kit** alvo contendo unidades **TaskNode** inacabadas e emite diagnósticos de coexistência para os demais frameworks.
_Avoid_: backlog tool, tracker plugin, project manager

**Kit Adapter**:
Uma ponte bidirecional para um **SDD Kit** específico que extrai unidades **TaskNode** canônicas de seus artefatos antes do agendamento e sincroniza os valores atualizados de **TaskStatus** de volta para o seu **Status Tracker** em um **Barrier Checkpoint** ou durante um **LIFO Wave Rollback**.
_Avoid_: parser, connector, loader

**Epic**:
Um grupo nomeado de unidades **TaskNode** relacionadas dentro de um **SDD Kit** (como uma iniciativa, funcionalidade ou fase) que define o escopo de seus identificadores e pode exigir um **Protected Contract** compartilhado antes que uma **Wave** possa começar.
_Avoid_: feature folder, milestone, initiative

**TaskNode**:
A única unidade canônica de trabalho dentro do núcleo, extraída de um **SDD Kit** e definida por seu **TaskStatus**, sua **Write Surface**, sua **Read Surface** e suas dependências em relação a outras unidades **TaskNode**.
_Avoid_: story, ticket, issue, work item (use esses termos apenas ao citar artefatos externos brutos de um **SDD Kit**)

**TaskStatus**:
A posição de um **TaskNode** em um semirreticulado monotônico de progresso: ao ser mesclado pelo **Monotonic Status Merger**, o estado avança apenas para frente rumo à conclusão, enquanto o retorno a um estado anterior ocorre exclusivamente mediante **Scope Escalation**, rejeição durante um **Partial Barrier Merge** ou **LIFO Wave Rollback**.
_Avoid_: state, stage, triage label

**Write Surface**:
O conjunto de arquivos do repositório previstos para criação ou modificação durante a execução de um **TaskNode**.
_Avoid_: target files, touched files, write_files

**Read Surface**:
O conjunto de arquivos do repositório cuja leitura ou importação é necessária durante a execução de um **TaskNode**, sem permissão para modificá-los.
_Avoid_: context files, read_files

**Status Tracker**:
Um artefato compartilhado pertencente a um **SDD Kit** externo que registra o **TaskStatus** atual de cada **TaskNode**; ele é atualizado por processos **Track Worker** paralelos durante uma **Wave** (reconciliado pelo **Monotonic Status Merger**) ou centralmente via **Kit Adapter** em um **Barrier Checkpoint**.
_Avoid_: status file, progress log, backlog file

**Protected Contract**:
Um artefato compartilhado de planejamento, arquitetura ou configuração pertencente a um **SDD Kit** externo (como uma constituição, contexto de **Epic**, configuração global ou registro estrutural imutável de **TaskNode**) que é atualizado apenas na branch principal fora da execução paralela (durante a **Wave 0** ou entre etapas de **Wave**) e bloqueado apenas para leitura para todo **Track Worker** durante uma **Wave**.
_Avoid_: locked spec, static doc, forbidden_files

### 2. Taxonomia de Arquivos e Grafo de Conflitos

**FileRole**:
A classificação arquitetural de um arquivo do repositório — **Spine File**, **Additive Registry** ou **Standard Module** — que rege como múltiplas unidades **TaskNode** podem referenciá-lo concorrentemente em suas respectivas **Write Surface**.
_Avoid_: file type, module category

**Spine File**:
Um módulo fundamental de esquema de dados, contrato ou núcleo de alta centralidade cuja inclusão na **Write Surface** de múltiplas unidades **TaskNode** exige serialização sequencial estrita em etapas distintas de **Wave**.
_Avoid_: core file, shared file, bottleneck

**Spine Bucket**:
Um diretório ordenado de artefatos sequenciais (como migrações de esquema ou registros de decisão arquitetural) dentro do qual a presença até mesmo de novos arquivos *com nomes distintos* na **Write Surface** de múltiplas unidades **TaskNode** é serializada em etapas distintas de **Wave** para evitar colisões de numeração.
_Avoid_: migration folder, locked directory

**Additive Registry**:
Um módulo de ponto de entrada que pode aparecer simultaneamente na **Write Surface** de múltiplas unidades **TaskNode** dentro da mesma **Wave** para registros independentes de comandos ou exportações de símbolos, sendo reconciliado deterministicamente na barreira pelo **AST Registry Merger**.
_Avoid_: shared router, union file

**Standard Module**:
Um módulo regular de lógica de negócios, apresentação ou teste no qual qualquer sobreposição de **Write Surface** entre duas unidades **TaskNode** proíbe executá-las na mesma **Wave**, a menos que **Intra-File Function Isolation** seja comprovado estaticamente.
_Avoid_: regular file, leaf file

**Intra-File Function Isolation**:
Uma condição verificada estaticamente que comprova que as alterações na **Write Surface** de duas unidades **TaskNode** têm como alvo funções existentes distintas dentro do mesmo **Standard Module**, com zero dependências de chamada diretas ou transitivas intra-arquivo entre elas.
_Avoid_: line-level scope, function lock

**Symbol Linking**:
Resolução estática de nomes de classes, funções/métodos e constantes em maiúsculas filtradas mencionados na especificação de um **TaskNode** para caminhos de arquivos do repositório, com poda de ambiguidade; opera estritamente em modo Impact-Only, adiciona arquivos apenas ao **Impact Radius**, nunca altera a **Write Surface** e gera sugestões de caminhos fora de **Spine File** quando a **Write Surface** está vazia (verificado por **Wave** antes do provisionamento do **Track Slot**).
_Avoid_: fuzzy matching, text search

**Impact Radius**:
A vizinhança no grafo de chamadas e importações ao redor da **Write Surface** de um **TaskNode**, abrangendo todos os módulos dependentes que podem ser afetados semanticamente por alterações nesses arquivos.
_Avoid_: blast radius, dependency tree

**Namespace Token**:
Um identificador global de interface externa — como uma flag de linha de comando, variável de ambiente ou rota HTTP — reivindicado na especificação de um **TaskNode**; entradas correspondentes de **Namespace Token** entre duas tarefas disparam uma **Type-2 Collision** e uma **ConflictEdge** bloqueante mesmo quando seus conjuntos de **Write Surface** não se intersectam.
_Avoid_: global key, symbol name

**Type-1 Collision**:
Uma interseção direta de **Write Surface** entre duas unidades **TaskNode** fora de arquivos **Additive Registry** e sem **Intra-File Function Isolation**, o que produziria marcadores textuais de conflito de merge se executadas concorrentemente.
_Avoid_: git conflict, file overlap

**Type-2 Collision**:
Um conflito semântico de segunda ordem — também chamado de *Semantic Merge-Bomb* — em que commits paralelos de **Track Branch** fazem merge de forma limpa sem marcadores textuais de conflito, mas quebram compilação, tipos, invariantes de execução ou a arquitetura do sistema. É particionado em oito classes mutuamente exclusivas: (A) *Quebra de Assinatura e Tipo*, (B) *Desvio Comportamental e de Padrões*, (C) *Colisão de Sequência em* **Spine Bucket**, (D) *Colisão de* **Namespace Token**, (E) *Contenção de Recursos Compartilhados e Ciclo de Vida*, (F) *Duplicação Semântica de Helpers*, (G) *Importação Circular Entre Branches* e (H) *Desvio de Manifesto de Dependências e Lockfile*.
_Avoid_: silent bug, logical conflict

**ConflictEdge**:
Uma aresta de restrição entre duas unidades **TaskNode** no grafo de conflitos do núcleo que proíbe colocá-las na mesma **Wave**. Ela pode ser uma *aresta de ordenação direcionada* (decorrente de dependências explícitas ou de um **Spine File** ou **Spine Bucket** compartilhado, exigindo ordem sequencial estrita de **Wave**) ou uma *aresta de incompatibilidade não direcionada* (decorrente de uma **Type-1 Collision** ou **Type-2 Collision**, proibindo apenas a execução na mesma **Wave**).
_Avoid_: dependency link, blocker

### 3. Agendamento de Ondas e Isolamento de Slots

**Wave 0**:
A fase de preparação pré-voo na branch principal do repositório antes da primeira **Wave** paralela, durante a qual alterações não confirmadas são limpas, artefatos **Protected Contract** necessários para grupos **Epic** selecionados são finalizados e helpers fundamentais compartilhados são extraídos.
_Avoid_: pre-flight step, setup phase

**WavePlan**:
O cronograma completo, determinístico e acíclico do repositório construído pelo núcleo, atribuindo 100% das unidades **TaskNode** inacabadas do **SDD Kit** ativo em etapas ordenadas de **Wave** de acordo com o seu grafo de **ConflictEdge**.
_Avoid_: roadmap, schedule file

**Wave**:
Uma única etapa de execução Bulk Synchronous Parallel contendo um conjunto de atribuições **WaveTrack** mutuamente livres de conflitos que executam concorrentemente até um **Barrier Checkpoint** compartilhado.
_Avoid_: batch, sprint, phase, stage

**WaveTrack**:
A atribuição lógica de uma ou mais unidades **TaskNode** sequenciais a um **Track Slot** específico pela duração de uma única **Wave**.
_Avoid_: slot, worktree, thread, lane

**Track Slot**:
Um diretório físico permanente de cópia de trabalho em disco que compartilha dependências pesadas de ambiente com o repositório principal e é reutilizado entre transições de **Wave** por meio de reset atômico no local, sem excluir o diretório.
_Avoid_: ephemeral worktree, track, container

**Track Branch**:
A branch isolada de controle de versão vinculada a um **Track Slot** durante a **Wave** ativa e integrada à branch principal no **Barrier Checkpoint**.
_Avoid_: feature branch, task branch

**Track Worker**:
Um processo de agente isolado de nível superior executado diretamente dentro do diretório de trabalho de um **Track Slot** para concluir sua **WaveTrack** atribuída sob a orientação do **Track Context** e dentro do perímetro do **LockManifest**.
_Avoid_: subagent, background thread, worker agent

**Track Context**:
O briefing operacional legível por humanos e agentes provisionado dentro de um **Track Slot** antes da execução, informando ao **Track Worker** sua **WaveTrack** (e unidades **TaskNode**) atribuída, sua **Write Surface** exclusiva, regras apenas de adição para **Additive Registry**, arquivos irmãos bloqueados e qualquer **Barrier Feedback** anterior.
_Avoid_: worker prompt, context dump

**LockManifest**:
O perímetro de segurança legível por máquina dentro de um **Track Slot** imposto pelo **Scope Guard**, definindo padrões de escrita permitidos, caminhos **Additive Registry** compartilhados, arquivos proibidos pertencentes a atribuições **WaveTrack** irmãs ou regras de **Protected Contract**, além de recursos isolados em tempo de execução, como uma porta de rede dedicada.
_Avoid_: permission file, acl config, blast radius

**Scope Guard**:
O mecanismo de imposição em três camadas dentro de um **Track Slot** que intercepta operações de arquivo, comandos de terminal e permissões de escrita no sistema de arquivos do **Track Worker** para bloquear qualquer mutação fora do **LockManifest**, mantendo limpo o status do controle de versão.
_Avoid_: sandbox, linter, firewall

**Scope Escalation**:
O protocolo estruturado em tempo de execução acionado quando um **Track Worker** encontra um arquivo proibido pelo **LockManifest**: durante a **Wave**, o **Track Worker** interrompe a mutação e registra uma solicitação de expansão e, no **Barrier Checkpoint**, o núcleo anexa o arquivo solicitado à **Write Surface** do **TaskNode** e adia a tarefa para uma **Wave** subsequente, reagendando o restante do **WavePlan**.
_Avoid_: lock violation, barrier NACK, permission error

### 4. Merge de Barreira e Recuperação

**Barrier Checkpoint**:
O portão de sincronização ao final de uma **Wave** onde cada **Track Branch** passa por auditoria de conformidade com **LockManifest**, análise pelo **Pre-Merge AST Diff Gate** e verificação do **Checkpoint Quality Gate** antes da integração na branch principal e progressão para a próxima **Wave**.
_Avoid_: sync point, release gate, merge step

**Pre-Merge AST Diff Gate**:
O analisador estático pré-barreira que inspeciona diffs entre as pontas paralelas de **Track Branch** *antes* do merge na branch principal para capturar defeitos estruturais de **Type-2 Collision** — importações circulares entre branches, desvio de assinaturas ou valores padrão, funções auxiliares novas duplicadas e colisões em lockfiles de dependências.
_Avoid_: linter, pre-commit hook

**Checkpoint Quality Gate**:
Uma verificação de projeto agnóstica à stack — como suítes de testes automatizados, checagem estática de tipos ou linting — executada em um **Barrier Checkpoint** para confirmar que a branch principal integrada permanece saudável.
_Avoid_: ci script, smoke test

**Monotonic Status Merger**:
O reconciliador determinístico de três vias para artefatos **Status Tracker** que seleciona o maior nível de **TaskStatus** entre a base e as branches sendo mescladas, garantindo integração de status sem conflitos.
_Avoid_: yaml resolver, git union merge

**AST Registry Merger**:
O mesclador determinístico de três vias baseado em árvore sintática para arquivos **Additive Registry** que combina com segurança importações, exportações e novas definições de nível superior disjuntas, falhando de modo fechado para **Partial Barrier Merge** se corpos de funções existentes ou símbolos colidentes forem modificados.
_Avoid_: text merger, regex merger

**Partial Barrier Merge**:
Um modo de integração de barreira no qual commits de **Track Branch** saudáveis entram incrementalmente na branch principal, enquanto atribuições **WaveTrack** com falha são isoladas e adiadas sem descartar o trabalho saudável das trilhas irmãs.
_Avoid_: best-effort merge, cherry-pick

**Culprit Isolation**:
O procedimento determinístico de isolamento em um **Barrier Checkpoint** que identifica com precisão qual **WaveTrack** específica quebrou um **Checkpoint Quality Gate** combinado, reproduzindo sequencialmente os merges candidatos de **Track Branch** sobre o prefixo saudável aceito.
_Avoid_: culprit bisection, git bisect, random retry

**Barrier Feedback**:
O payload diagnóstico estruturado emitido pelo núcleo quando uma **WaveTrack** falha em um **Barrier Checkpoint** (no merge, no **Pre-Merge AST Diff Gate** ou no **Checkpoint Quality Gate**), capturando o estágio da falha, a saída de erro e a referência para sua **Safety Backup Branch** para injeção no **Track Context** da próxima **Wave**.
_Avoid_: barrier NACK, error log, scope escalation, crash report

**Safety Backup Branch**:
Uma branch imutável de backup no controle de versão criada automaticamente antes de rejeitar uma **WaveTrack** com falha no **Pre-Merge AST Diff Gate** ou durante um **Partial Barrier Merge**, ou antes de executar um **LIFO Wave Rollback**, garantindo que nenhum código produzido por um **Track Worker** seja perdido permanentemente.
_Avoid_: temp branch, stash, backup ref

**Wave Abort**:
O cancelamento de uma **Wave** ativa *ainda não mesclada*, resetando todas as cópias de trabalho dos **Track Slot** de volta para a ponta atual da branch principal sem alterar a branch principal nem o histórico de **Wave** concluídas anteriormente.
_Avoid_: wave rollback, git reset

**LIFO Wave Rollback**:
A reversão transacional da **Wave** *mesclada* mais recentemente em ordem estrita Last-In-First-Out, preservando uma **Safety Backup Branch**, revertendo a branch principal para seu commit pré-barreira e restaurando o **TaskStatus** das unidades **TaskNode** afetadas via **Kit Adapter**.
_Avoid_: git revert, wave abort

### 5. Políticas de Execução e Contratos Externos

**EffortTier**:
Uma indicação grosseira padrão de complexidade cognitiva (baixa, média ou alta) atribuída a um **TaskNode** como fallback quando nenhum **Routing Override** externo é fornecido.
_Avoid_: model tier, cost tier

**TaskStructuralSignals**:
Um vetor determinístico de métricas estáticas de complexidade calculado para cada **TaskNode** (cobrindo tamanho da **Write Surface**, centralidade de módulo, envolvimento de **Spine File**, volume de código e grau de **ConflictEdge**) e exportado no **WavePlan** para sistemas externos de roteamento.
_Avoid_: token estimate, cost score

**Routing Override**:
Um contrato externo de entrada que fornece seleção de modelo, esforço de raciocínio e substituições de modo de execução por **TaskNode** — elaborado por um sistema externo de roteamento ou operador — que prevalece sobre o **EffortTier** padrão ao iniciar um **Track Worker**.
_Avoid_: internal router config, model map

**TaskIntentVector**:
*(Planejado)* Um passaporte estruturado de intenção semântica extraído da especificação de um **TaskNode** antes que qualquer código seja escrito, capturando novos utilitários propostos, invariantes comportamentais modificados, entradas de **Namespace Token** reivindicadas e recursos de execução compartilhados.
_Avoid_: embedding, prompt summary

**Intent Collision Classifier**:
*(Planejado)* Um classificador pareado opcional que compara os passaportes **TaskIntentVector** de pares de **TaskNode** disjuntos em arquivos durante a construção do **WavePlan** para injetar restrições preventivas de **ConflictEdge** contra riscos latentes de **Type-2 Collision**.
_Avoid_: llm planner, duplicate checker

**Bounded Cyclic Review**:
Uma política autônoma de execução de **WaveTrack** na qual um **Track Worker** e um revisor independente iteram dentro de um orçamento estrito de ciclos, congelando o código mediante um veredito qualificado e amortecendo oscilações repetitivas de correção e quebra.
_Avoid_: infinite agent loop, parent polling

**Run Manifest**:
O registro estruturado de fatos de execução gravado em um **Barrier Checkpoint** estritamente antes do reset dos **Track Slot**, capturando hashes de commit, arquivos alterados, restrições **ConflictEdge** prevenidas e identificadores de sessão de **Track Worker** para auditoria e sistemas externos de observabilidade.
_Avoid_: telemetry log, trace dump

---

## Relacionamentos (Relationships)

- Um repositório pode conter artefatos de múltiplos **SDD Kit**; o núcleo ativa um **SDD Kit** e emite diagnósticos de coexistência para quaisquer diretórios de **SDD Kit** inativos.
- Um **SDD Kit** é conectado por exatamente um **Kit Adapter**, que traduz seus artefatos em unidades **TaskNode** agrupadas por **Epic**, identifica seus arquivos **Status Tracker** e protege seus arquivos **Protected Contract**.
- Todo **TaskNode** declara um **TaskStatus**, uma **Write Surface**, uma **Read Surface** e **TaskStructuralSignals**; **Symbol Linking** preenche apenas seu **Impact Radius** (sem jamais alterar a **Write Surface**) e emite sugestões quando a **Write Surface** está vazia, com verificação por **Wave** antes do provisionamento do **Track Slot**.
- Todo arquivo do repositório recebe um **FileRole** (**Spine File**, **Additive Registry** ou **Standard Module**), e diretórios sequenciais ordenados são agrupados como um **Spine Bucket**.
- Conjuntos sobrepostos de **Write Surface** produzem uma **Type-1 Collision**, salvo quando isolados por **Additive Registry** ou **Intra-File Function Isolation**; interações semânticas envolvendo **Impact Radius**, **Spine Bucket**, **Namespace Token** ou **TaskIntentVector** produzem uma **Type-2 Collision**.
- Toda dependência, **Type-1 Collision** e **Type-2 Collision** pré-plano (incluindo aquelas previstas por um **Intent Collision Classifier**) torna-se uma **ConflictEdge** no **WavePlan**.
- Um **WavePlan** particiona 100% das unidades **TaskNode** inacabadas em etapas ordenadas de **Wave** precedidas pela **Wave 0**.
- Cada **Wave** contém atribuições **WaveTrack** mutuamente livres de conflitos, e cada **WaveTrack** vincula-se a um **Track Slot** permanente, uma **Track Branch**, um **Track Worker**, um **Track Context** e um **LockManifest** imposto pelo **Scope Guard**.
- Uma **Scope Escalation** registrada durante uma **Wave** é resolvida no **Barrier Checkpoint**, expandindo a **Write Surface** do **TaskNode** e reagendando-o em uma **Wave** posterior; um **Barrier Checkpoint** com falha isola o culpado via **Partial Barrier Merge** e **Culprit Isolation**, preserva seu trabalho em uma **Safety Backup Branch** e passa **Barrier Feedback** para o **Track Context** da próxima **Wave**.
- Uma **Wave** termina em um **Barrier Checkpoint** executando **Pre-Merge AST Diff Gate**, **Monotonic Status Merger**, **AST Registry Merger** e **Checkpoint Quality Gate**, registrando em seguida um **Run Manifest** antes de resetar os diretórios **Track Slot**.
- Antes que um **Barrier Checkpoint** realize o merge, uma **Wave** é cancelada via **Wave Abort**; após a integração na branch principal, a **Wave** mais recente é revertida via **LIFO Wave Rollback**.
- **TaskStructuralSignals** fluem para fora rumo a sistemas externos de roteamento, **Routing Override** flui para dentro para prevalecer sobre **EffortTier** no lançamento de um **Track Worker** e **Run Manifest** flui para fora rumo a sistemas externos de observabilidade.

---

## Diálogo de exemplo (Example dialogue)

### 1. Ingestão multikit, contratos e vinculação de símbolos

> **Desenvolvedor:** "Este repositório ainda tem artefatos antigos de um **SDD Kit**, enquanto o roadmap ativo vive em outro **SDD Kit**. E as descrições dos novos **TaskNode** não listam caminhos de arquivos — apenas nomes de classes."
> **Especialista do domínio:** "O núcleo detecta ambos, ativa apenas o **SDD Kit** com unidades **TaskNode** inacabadas e emite um aviso sobre a coexistência. O respectivo **Kit Adapter** carrega as tarefas e o **Symbol Linking** coloca esses caminhos apenas no **Impact Radius**, emitindo sugestões para a **Write Surface** vazia antes do provisionamento do **Track Slot**."
>
> **Desenvolvedor:** "Espere — e se um **TaskNode** já tiver uma **Write Surface** explícita, e seu texto também mencionar uma classe de modelo de dados central vinda de um **Spine File**?"
> **Especialista do domínio:** "Como o **Symbol Linking** nunca altera a **Write Surface**, esse **Spine File** referenciado indiretamente vai estritamente para o **Impact Radius** em vez da **Write Surface**, evitando um **ConflictEdge** falso. E lembre-se: enquanto o **Status Tracker** é reconciliado conforme as regras do **SDD Kit**, o **Protected Contract** do **Epic** permanece bloqueado apenas para leitura durante toda a **Wave**."

### 2. Planejamento de colisões sem sobreposição de arquivos

> **Desenvolvedor:** "Por que duas unidades **TaskNode** com o mesmo **Additive Registry** em sua **Write Surface** caíram na mesma **Wave**, enquanto duas tarefas criando arquivos completamente diferentes na pasta de migrações foram separadas?"
> **Especialista do domínio:** "O **Additive Registry** permite acréscimos paralelos porque o **AST Registry Merger** os reconcilia deterministicamente na barreira. Já a pasta de migrações é um **Spine Bucket** — criar dois arquivos concorrentemente ali causa uma **Type-2 Collision** nos números de sequência, então o núcleo adiciona uma **ConflictEdge** direcionada."
>
> **Desenvolvedor:** "E quanto a duas tarefas que miram arquivos **Standard Module** totalmente separados e que nem sequer importam um ao outro?"
> **Especialista do domínio:** "Elas rodam em paralelo, a menos que reivindiquem o mesmo **Namespace Token** — como a mesma flag de linha de comando ou rota — o que adiciona uma **ConflictEdge** não direcionada. Por outro lado, se duas tarefas compartilham um **Standard Module**, elas precisam comprovar **Intra-File Function Isolation** ou serão separadas entre ondas."

### 3. Isolamento de slots e escalonamento dinâmico de escopo

> **Desenvolvedor:** "Terminamos a **Wave 0** e lançamos três processos **Track Worker** em seus diretórios **Track Slot**. Na metade do caminho, um worker percebe que precisa editar um arquivo utilitário bloqueado por uma **WaveTrack** irmã."
> **Especialista do domínio:** "O **Scope Guard** bloqueia a escrita imediatamente com base no **LockManifest**. Em vez de forçar um conflito, o **Track Worker** dispara uma **Scope Escalation** e interrompe a mutação desse arquivo."
>
> **Desenvolvedor:** "Isso estraga o resto da **Wave**?"
> **Especialista do domínio:** "De forma alguma. No **Barrier Checkpoint**, as trilhas irmãs saudáveis fazem merge normalmente. O núcleo adiciona esse arquivo utilitário à **Write Surface** do **TaskNode** escalado e o reagenda automaticamente na próxima **Wave** do **WavePlan**."

### 4. Merge parcial de barreira, recuperação e rollback

> **Desenvolvedor:** "No **Barrier Checkpoint**, o **Pre-Merge AST Diff Gate** passou e o **Monotonic Status Merger** reconciliou o **Status Tracker**, mas o **Checkpoint Quality Gate** combinado falhou. Perdemos todas as três trilhas?"
> **Especialista do domínio:** "Não — é exatamente isso que o **Partial Barrier Merge** evita. A **Culprit Isolation** reproduz sequencialmente cada **Track Branch** sobre o prefixo saudável aceito, integra as branches saudáveis e isola a **WaveTrack** com falha."
>
> **Desenvolvedor:** "O que acontece com o código que o **Track Worker** com falha já escreveu?"
> **Especialista do domínio:** "Antes de resetar o **Track Slot**, o núcleo preserva os commits dele em uma **Safety Backup Branch**, reseta o **TaskStatus** daquele **TaskNode** e anexa o **Barrier Feedback** ao **Track Context** da próxima **Wave**. Se tivéssemos cancelado antes do merge, isso seria um **Wave Abort**; se descobríssemos um bug *depois* de a onda ser mesclada, executaríamos um **LIFO Wave Rollback**."

### 5. Verificações preventivas de intenção e contratos externos de cintura estreita

> **Desenvolvedor:** "E se duas tarefas estiverem planejando escrever do zero um novo helper de normalização de caminhos? Nenhuma das funções existe ainda, então o **Impact Radius** estático vê zero sobreposição."
> **Especialista do domínio:** "Sob o fluxo planejado de passaporte de intenção, cada tarefa recebe um **TaskIntentVector** descrevendo seus utilitários e invariantes propostos. Um **Intent Collision Classifier** opcional compara esses vetores e insere uma **ConflictEdge** preventiva — ou empurra o helper compartilhado para a **Wave 0** — antes que qualquer **Track Worker** comece."
>
> **Desenvolvedor:** "E onde ficam os benchmarks de modelos, a seleção de esforço de raciocínio e as análises de custo de tokens?"
> **Especialista do domínio:** "Fora deste núcleo. Exportamos **TaskStructuralSignals** no **WavePlan**, aceitamos decisões de modelo por tarefa de fora para dentro via **Routing Override** (recorrendo a **EffortTier** apenas quando omitido) e emitimos um **Run Manifest** na barreira para ferramentas externas de observabilidade."

---

## Ambiguidades sinalizadas (Flagged ambiguities)

- **Conflação entre "Track" / "Worktree" (resolvida):** Anteriormente usados de forma intercambiável para três conceitos distintos. Resolvido: **WaveTrack** é a atribuição lógica de cronograma dentro de uma **Wave**; **Track Slot** é o diretório físico permanente de cópia de trabalho em disco; **Track Branch** é a branch temporária de controle de versão ativa durante essa **Wave**.
- **"Story" / "Ticket" / "Issue" vs `TaskNode` (resolvida):** Frameworks **SDD Kit** externos chamam itens de trabalho de stories, tickets ou issues, e alguns manifestos serializados mantêm chaves legadas por compatibilidade. Dentro deste domínio, **TaskNode** é o único termo canônico.
- **"Blast radius" vs `Impact Radius` vs `LockManifest` (resolvida):** Anteriormente sobrecarregado tanto para propagação no grafo de chamadas quanto para imposição de bloqueio de escrita. Resolvido: **Impact Radius** é a vizinhança semântica de chamadas e importações ao redor de uma **Write Surface**; **LockManifest** (imposto pelo **Scope Guard**) é o perímetro de acesso de escrita dentro de um **Track Slot**.
- **`Spine File` vs `Spine Bucket` vs `Additive Registry` (resolvida):** Um **Spine File** serializa edições em um único arquivo existente de alta centralidade; um **Spine Bucket** serializa a criação de novos arquivos *distintos* dentro de um diretório numerado sequencialmente; um **Additive Registry** permite acréscimos concorrentes na mesma **Wave**, reconciliados pelo **AST Registry Merger**.
- **`Type-2 Collision` vs aresta semântica no grafo de chamadas (resolvida):** A sobreposição de **Impact Radius** no grafo de chamadas é apenas um mecanismo (principalmente Classe A) dentro da taxonomia mais ampla de **Type-2 Collision** (Classes A–H), que também abrange **Spine Bucket**, **Namespace Token**, verificações do **Pre-Merge AST Diff Gate** e previsões do **Intent Collision Classifier**.
- **`Scope Escalation` vs `Barrier Feedback` (resolvida):** **Scope Escalation** é iniciada *por um **Track Worker** durante uma **Wave*** quando bloqueado pelo **LockManifest** e resolvida no **Barrier Checkpoint**; **Barrier Feedback** é emitido *pelo núcleo em um **Barrier Checkpoint*** quando falham verificações de merge, **Pre-Merge AST Diff Gate** ou **Checkpoint Quality Gate**.
- **`Wave Abort` vs `LIFO Wave Rollback` (resolvida):** **Wave Abort** cancela uma **Wave** *ainda não mesclada* dentro dos diretórios **Track Slot** sem tocar na branch principal; **LIFO Wave Rollback** reverte transacionalmente a **Wave** *mesclada* mais recentemente na branch principal com uma **Safety Backup Branch** e reset de **TaskStatus**.
- **`EffortTier` vs `Routing Override` e sistemas externos de fábrica (resolvida):** Produtos específicos externos de roteamento ou observabilidade pertencem a contextos delimitados separados fora deste glossário. Este domínio detém apenas suas portas de cintura estreita (**TaskStructuralSignals**, **Routing Override**, **Run Manifest**) e mantém **EffortTier** estritamente como um fallback grosseiro padrão.
