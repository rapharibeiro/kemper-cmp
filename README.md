# kemper-cmp

Fundação para um servidor MCP (Model Context Protocol) voltado ao Kemper
Profiler Player Level III no macOS. O nome do repositório é `kemper-cmp`.
Esta etapa oferece um simulador e um diagnóstico de portas MIDI.
Ainda não implementa servidor MCP, leitura SysEx ou edição de rigs.

## Teste offline

Na raiz do projeto, com Python 3.12 ou superior e uv instalado:

```sh
uv run --no-sync python -m kemper_cmp simulate
uv run --no-sync python -m unittest discover -s tests -v
```

Se ainda não houver ambiente virtual, use `uv run --no-project --python 3.12`
no lugar de `uv run --no-sync`. O simulador retorna JSON com
`"source": "simulation"`. Nome, ganho e estados dos oito efeitos são fictícios.
O simulador substitui a leitura do rig, sem emular mensagens MIDI.

## Diagnóstico USB

Com acesso ao PyPI, execute na raiz do projeto:

```sh
uv run --extra midi python -m kemper_cmp ports
```

1. Registre a lista inicial com o Player desconectado.
2. Conecte o Player ao Mac pela USB-B e repita com o Rig Manager fechado.
3. Abra o Rig Manager e repita. Compare os nomes em `inputs` e `outputs`.

O comando apenas enumera portas. Listas vazias indicam que o backend não
encontrou portas. Uma falha de inicialização retorna erro e código 1.
A presença de portas não comprova comunicação SysEx simultânea.
O próximo teste será consultar o nome do rig e comparar com o Rig Manager.

Para rodar a suíte com pytest, use `uv run --extra test python -m pytest -q`.
