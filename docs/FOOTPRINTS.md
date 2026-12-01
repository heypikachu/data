# Protocolo obrigatório de pegadas da dexH!P

Desde 01/12/2026, nenhuma ficha nova ou alteração poderá passar pelo Quality Gate com uma pegada externa, ausente sem comprovação, inválida, vazia ou sem transparência.

## Durante a criação do JSON

1. Confirmar a pegada original da espécie e a edição de referência. Respeitar direitos, termos de uso e atribuições obrigatórias.
2. Cadastrar a morfologia, identificar o PNG original e manter a fonte HTTPS no campo `morphology.footprint.source` (rastreabilidade).
3. Na cópia de trabalho, executar o preparador:
   ```bash
   node scripts/footprints.cjs --prepare pidgeot --url https://raw.githubusercontent.com/pret/pokeemerald/master/graphics/pokemon/pidgeot/footprint.png --source https://github.com/pret/pokeemerald/blob/master/graphics/pokemon/pidgeot/footprint.png --white-background
   ```
   Para outro original, substituir espécie e URLs. Se o original já for transparente, omitir `--white-background`. Para arquivo baixado, utilizar `--input arquivo.png --source URL` no lugar de `--url`.
4. O preparador conserva as dimensões e silhueta, remove somente fundo branco bicolor confirmado e grava PNG RGBA. Ele vincula a URL própria e o nome `FNNNN.png` no JSON. Não substitui arquivos existentes diferentes sem revisão e autorização explícita via `--replace`.
5. Versionar o PNG e o JSON na mesma PR. Executar `node scripts/footprints.cjs --self-test` e `node scripts/footprints.cjs --check-all`. O Quality Gate repete essas verificações em todas as fichas, sem consultar as fontes externas.

## Ausência real

Usar `status: "absent"`, nome, descrição e fonte de comprovação apenas quando o registro original realmente não tiver pegada identificável. Não adicionar ícone nem utilizar este estado para contornar falha de pesquisa/download. Preservar o card de Poké Bola já aprovado.

## Hospedagem e limites

Pasta oficial: `pokemon/media/footprints/`. URL em produção: `https://raw.githubusercontent.com/heypikachu/data/main/pokemon/media/footprints/FNNNN.png`. A referência original não deve servir de URL de renderização.

A validação verifica formato, integridade, dimensões, transparência, presença de silhueta escura, nome, arquivo local e referência documentada. A correspondência factual da pegada à espécie e a autorização de uso exigem revisão editorial. PNGs fora do formato suportado devem ser tratados antes de integrar, nunca substituídos por uma pegada inventada.

Migradas as 18 fichas existentes nesta data: 16 pegadas locais; Metapod e Kakuna com ausência documentada. Utilizadas as silhuetas históricas originais de Emerald, sem inventar pixels. O fluxo cobre as pegadas, não declara independência de todos os demais recursos gráficos da dexH!P.
