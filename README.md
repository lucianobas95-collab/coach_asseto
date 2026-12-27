# ACC Coach

Aplicativo para o Assetto Corsa Competizione no Windows. Validado com Python 3.13.
A execução usa a biblioteca padrão do Python com Tkinter e, para a voz, o Windows PowerShell com System.Speech.

## Como usar

Abra [ACC_Coach.exe](./dist/ACC_Coach.exe) para iniciar a interface gráfica sem janela de console.
Esse é o único executável distribuído. Ele inclui o Python e pode ser iniciado antes do jogo.
Se você usava a versão gráfica anterior, atualize os atalhos do Windows para apontar para esse arquivo.

### Como o relatório seleciona voltas

O gráfico usa a mesma leitura do CSV que o relatório. Reabra o relatório para incluir dados novos.
Para estimar o tempo de uma volta, o programa procura uma leitura nos primeiros 15% da pista e outra
nos últimos 15%, nessa ordem, com mais de 30 segundos no cronômetro. Se o cronômetro voltar mais de
30 segundos sem mudar o número da volta, vale a última passagem completa desse número.

O relatório e o gráfico exigem pelo menos 15 amostras nesse intervalo. O analisador de voltas do
console exige 50. Essa estimativa por posição não indica se o jogo validou a volta.
O cálculo de consumo usa apenas voltas que atendem a esses critérios. As leituras de pneus continuam
disponíveis mesmo se a sessão terminar antes de completar uma volta.

## Desenvolvimento e diagnóstico

Os atalhos abaixo continuam disponíveis para executar o código-fonte com o Python local.

- [start_desktop.bat](./start_desktop.bat) abre a interface com telemetria, coach por voz, relatório e gráfico.
- [start_recorder_and_coach.bat](./start_recorder_and_coach.bat) inicia o gravador e o coach de voz em consoles separados.
- `python record_telemetry.py` grava a telemetria e `python voice_coach.py` executa o coach por voz.
- `python console_coach.py` combina gravação e voz em um único console.
- [compare_laps.bat](./compare_laps.bat) compara as duas melhores voltas completas.
- [analyze_setup.bat](./analyze_setup.bat) analisa o acerto a partir da sessão mais recente com dados válidos.

Para testar a integração com o jogo, execute
`python monitor_telemetry.py` para monitorar a memória e `python monitor_broadcast.py` para a transmissão local na porta UDP 9000.

## Organização

Os scripts da raiz iniciam cada modo. O pacote [acc_coach](./acc_coach/) concentra as regras e integrações.

- [shared_memory.py](./acc_coach/shared_memory.py) abre os mapas do ACC e entrega cópias de cada leitura.
  [race_broadcast.py](./acc_coach/race_broadcast.py) recebe a classificação por UDP e calcula os intervalos.
- [console_session.py](./acc_coach/console_session.py) e [race_weekend.py](./acc_coach/race_weekend.py) controlam as sessões.
  Ambos usam [driving_coach.py](./acc_coach/driving_coach.py) para avaliar a pilotagem.
- [telemetry_csv.py](./acc_coach/telemetry_csv.py) lê e grava as amostras.
  [reference_store.py](./acc_coach/reference_store.py) guarda referências e histórico por pista.
- [telemetry_analysis.py](./acc_coach/telemetry_analysis.py) reúne os cálculos dos relatórios e gráficos.
  [pit_report.py](./acc_coach/pit_report.py) prepara o relatório de box e as séries de dados.
  [lap_chart.py](./acc_coach/lap_chart.py) desenha o gráfico no Tkinter.

O console grava `session_*.csv` com 19 colunas. A interface acumula as sessões do fim de semana em
`weekend_*.csv` com 24 colunas, incluindo combustível e deslizamento das rodas.
As [gravações](./laps/) e as [referências](./references/) ficam ao lado dos scripts ou do executável em uso.
O histórico diário fica em [lap_history.json](./references/lap_history.json).

Para manter a compatibilidade, o programa também lê os CSVs com prefixo `sessao_` e procura gravações na pasta
antiga `voltas`. Se encontrar apenas a pasta `referencias` ou o arquivo `historico.json`, continua usando esses
caminhos. Os cabeçalhos dos CSVs e as chaves dos JSONs mantêm o formato anterior.

### Convenções de nomes

O código usa inglês, com `snake_case` para arquivos de código, módulos, funções, métodos e variáveis,
`PascalCase` para classes e `UPPER_SNAKE_CASE` para constantes. A interface, os relatórios e os avisos
de voz continuam em português.

## Verificação e empacotamento

Execute `python -m unittest discover -v` na raiz com Python 3.11 ou superior.
Os testes dispensam o jogo e usam arquivos temporários. Os testes dos mapas do Windows são específicos da plataforma.

Com Ruff e PyInstaller instalados no ambiente de desenvolvimento, execute na raiz do projeto

```powershell
ruff check .
ruff format --check .
python -m PyInstaller build_desktop.spec
```

O último comando empacota [desktop_app.py](./desktop_app.py) em [dist/ACC_Coach.exe](./dist/ACC_Coach.exe).
Para testar uma compilação separada, execute `python -m PyInstaller --distpath build/validation build_desktop.spec`.
