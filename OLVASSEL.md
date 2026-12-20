# U1 TowerLess: prime torony nélküli többszínű nyomtatás

Állapot: 2026-12-20, v0.1. A kód valódi U1-es G-kódon ellenőrizve fut, **nyomtatón még nem próbáltuk**. A csomagban van a második téma is: SwapLess (több réteg egy fejjel), lásd lent.

A programok üzenetei és megjegyzései angolul vannak. A korábban legenerált `kiserlet_*` mappák fájl- és oszlopnevei még magyarok (`terv.csv`, `eredmeny.csv`, `hiany_mm`). Az új futtatások `plan.csv`, `results.csv`, `gap_mm` néven írnak, a kiértékelő mindkét változatot elfogadja.

## Fájlok

| Fájl | Mire való |
|---|---|
| `u1_towerless.py` | Utófeldolgozó: torony nélkül szeletelt G-kódba állásidő-függő prime-ot tesz |
| `u1_prime_experiment.py` | Mérőkísérlet: tesztnyomat generálása, majd a mérés kiértékelése |
| `u1_swaplog.py` | Napló: valódi fejcsere-idők és állásidők Moonrakerből (csak olvas) |
| `u1_swaptime.py` | Cseremérő: a naplóból kiszámolja, mennyi egy fejcsere és mennyi időt visz el a torony |
| `u1_swapless.py` | SwapLess utófeldolgozó: egy fej több réteget rajzol egymás után, kevesebb fejcsere |
| `kiserlet_gyors/` | 64 csíkos kapuvizsga (kb. 22 perc + indítás) |
| `kiserlet_teljes/` | 154 csíkos teljes mérés (kb. 60 perc + indítás) |

## Amit a gépedről ellenőriztem (Moonraker, csak olvasás)

- A szeletelő Snapmaker Orca 2.4.1, relatív extrudálással.
- A gyári profil az álló fejet 70 °C-ra hűti, és 30 másodperccel a használat előtt fűti vissza.
- Fejcserekor 10 mm-t húz vissza, torony nélkül ezt tolja vissza a darabnál (`G1 E10 F1800`).
- Minden dokk mellett van kidobó- és tisztítóállomás. A makrók megvannak a gépen:
  `MOVE_TO_DISCARD_FILAMENT_POSITION`, `INNER_PREEXTRUDE_FILAMENT`, `INNER_CUTOFF_BASE_DISCARD`,
  `INNER_ROUGHLY_CLEAN_NOZZLE_BASE_DISCARD`, `INNER_DISCARD_FILAMENT_BASE_DISCARD`.
- A gyári indítóblokk maga is ezt az állomást használja nyomtatás elején.

## A két prime-mód

- **dock**: felvétel után a fej a saját kidobóállomásán tolja vissza a szálat és nyom ki pluszt, a gép letisztítja a fúvókát, utána megy a darabhoz. Bármelyik rétegen működik, nem kell hozzá kitöltés.
- **part**: a plusz a darabon belül megy ki. Csak akkor rejtett, ha a csere utáni első elem kitöltés (`Print infill first`).
- **auto** (alap): part, ha az első elem ritka kitöltés, különben dock.

## 1. Kapuvizsga

A tálca legyen üres, mind a 4 fejben PLA. Az első futásnál maradj a gép mellett.

```bash
export U1_PRINTER=http://NYOMTATO_IP:7125   # a nyomtatód címe
# napló indítása (külön ablakban, a nyomtatás végén magától leáll)
python3 -u u1_swaplog.py --out naplo/gyors1
# feltöltés és indítás
curl -H "Expect:" --http1.1 -F root=gcodes -F file=@kiserlet_gyors/TowerLess_prime_teszt_64csik.gcode $U1_PRINTER/server/files/upload
curl -X POST "$U1_PRINTER/printer/print/start?filename=TowerLess_prime_teszt_64csik.gcode"
```

## 2. Mérés

Nyisd meg a `kiserlet_gyors/terkep.svg` térképet. Minden mért csíknál nézd a bal alsó sarkot (türkiz kör): ha az első sor eleje hiányzik, a hiány hosszát mm-ben írd az `eredmeny.csv` `hiany_mm` oszlopába. Ha teli, 0.

Kezelések: `none` = gyári indulás, `dockF0`/`dockF2` = gyors dokk-prime +0/+2 mm, `dockS2` = gyári makróval, `part2` = darabon belüli +2 mm.

## 3. Kiértékelés

```bash
python3 u1_prime_experiment.py analyze --results kiserlet_gyors/eredmeny.csv --uses naplo/gyors1_uses.csv
```

Kimenet: `calibration.json` (állásidő → plusz prime), és hogy szintenként melyik kezelés volt a legjobb.

## 4. Valódi modell

Szeletelj torony nélkül, majd:

```bash
python3 u1_towerless.py --cal kiserlet_gyors/calibration.json modell.gcode
```

Az eredmény `modell_towerless.gcode`, mellette CSV minden fejcseréről. Kalibráció nélkül a program nem mért alapértékekkel fut, és ezt ki is írja.

## Ismert korlátok

- A gyors dokk-sor a gyári makrókból van összerakva, de ebben a sorrendben nyomtatás közben még nem futott.
- Az állásidő a G-kódból becsült (gyorsulás nélkül). A fejcsere ideje mért érték alapján 6 mp (lásd „Mért csereidő”).
- A tesztnyomatok ütemezése még 12 mp-es cserével készült, ezért a valódi állásidők rövidebbek lesznek a tervezettnél. A kiértékelés a napló mért állásidejét használja, ha megadod a `--uses` fájlt.
- A dokk-prime ideje még nincs mérve.
- A kiértékelés elsőrendű modell: hiány hossza × vonal-keresztmetszet × 1,5 biztonság.
- Bekapcsolt toronnyal szeletelt fájlt a program visszautasít.

## Mért csereidő (u1_swaptime.py)

```bash
python3 u1_swaptime.py naplo/<név>_raw.csv --tower-box 212,0,271,62
```

Mérés: 2026-12-20, `assemble_1_PLA_1h37m.gcode` (toronnyal szeletelt, 4 × PLA, 67 fejcsere a fájlban). A napló első 38 perce, 27 rendes csere, mintavétel 0,5 mp:

| Mit | Medián | Átlag | Legkisebb–legnagyobb |
|---|---|---|---|
| Fejcsere, emeléstől visszaeresztésig | 5,6 mp | 5,8 mp | 5,1–6,8 mp |
| Idő a toronynál a csere után | 10,6 mp | 12,9 mp | 10,3–24,0 mp |
| Egy csere teljes ára toronnyal | 17,2 mp | 19,4 mp | |

A naplózott 38 percből 6,5 perc telt a toronynál. A torony helye a fájl beállításaiból (`wipe_tower_x = 214.5`, `wipe_tower_y = 14`) és a naplóból (X 218–254, Y 20–52) jön.

Egy csere 21 mp-ig tartott: ott a fej a dokk előtti kidobóhelyen (Y = 300,5) állt kb. 9 mp-et. A többi 27 cserénél ilyen megállás nem volt.

## SwapLess: több réteg egy fejjel (u1_swapless.py)

Ha a színek a tárgyasztalon elég messze vannak egymástól, egy fej egymás után több réteget is megrajzol a saját területén, és csak utána jön a következő fej. Kevesebb fejcsere, rövidebb nyomtatás, kevesebb prime.

```bash
python3 u1_swapless.py modell.gcode -o modell_sw.gcode
python3 u1_towerless.py --mode dock modell_sw.gcode -o modell_sw_tl.gcode
```

Beépített ellenőrzés. Ha bármelyik hibát talál, a program nem ír fájlt:

- minden extrudáló mozgás megvan, ugyanazzal a fejjel, ugyanazon a magasságon;
- a visszahúzás és a visszatöltés állapota végig rendben van;
- egy átállás sem halad el nála magasabb, már kinyomtatott anyag közelében;
- nyomtatás közben a szintkülönbség nem lépi túl a `--max-dz` értéket.

Eddigi eredmény, csak számítógépen: a floppy stencil fájlon 18 helyett 9 fejcsere, mind a 46 787 extrudáló mozgás egyezik. Külön próba igazolta, hogy az ellenőrzés megfogja a veszélyes átállást. **Nyomtatón még nem futott.**

Nem mért alapértékek: `--clear-radius 8` és `--max-dz 0.6`. Nyomtatás előtt le kell mérni, mennyivel lóg lejjebb a fúvóka hegye a fej következő legalsó pontjánál. A `--max-dz` ennél kisebb legyen.

Korlátok:

- Toronnyal szeletelt fájlt nem fogad el.
- Az első réteg mindig változatlan marad.
- Ahol a színek összeérnek, ott nem von össze rétegeket, tehát egybeépített többszínű tárgyon nem segít.
- Lapos, néhány rétegű darabon keveset hoz.
