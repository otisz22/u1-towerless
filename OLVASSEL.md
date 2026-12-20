# U1 TowerLess: prime torony nélküli többszínű nyomtatás

Állapot: 2026-12-20, v0.2. A 64 csíkos tesztnyomat lefutott az U1-en, a gyors dokk-prime nyomtatás közben működik. A csíkok kiértékelése és a kalibráció még hátravan, feldolgozott valódi modellt még nem nyomtattunk. A csomagban van a második téma is: SwapLess (több réteg egy fejjel), lásd lent.

A programok üzenetei és megjegyzései angolul vannak. A tesztnyomatok a `test_quick/` és a `test_full/` mappában vannak (`plan.csv`, `results.csv`, `map.svg`). A kiértékelő a régebbi magyar oszlopneveket is elfogadja.

## Fájlok

| Fájl | Mire való |
|---|---|
| `u1_towerless.py` | Utófeldolgozó: torony nélkül szeletelt G-kódba állásidő-függő prime-ot tesz |
| `u1_prime_experiment.py` | Mérőkísérlet: tesztnyomat generálása, majd a mérés kiértékelése |
| `u1_swaplog.py` | Napló: valódi fejcsere-idők és állásidők Moonrakerből (csak olvas) |
| `u1_swaptime.py` | Cseremérő: a naplóból kiszámolja, mennyi egy fejcsere és mennyi időt visz el a torony |
| `u1_swapless.py` | SwapLess utófeldolgozó: egy fej több réteget rajzol egymás után, kevesebb fejcsere |
| `test_quick/` | 64 csíkos kapuvizsga (a csíkok kb. 17 perc + kb. 5 perc indítás) |
| `test_full/` | 154 csíkos teljes mérés (becsülve kb. 45 perc + indítás) |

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
curl -H "Expect:" --http1.1 -F root=gcodes -F file=@test_quick/TowerLess_prime_test_64strips.gcode $U1_PRINTER/server/files/upload
curl -X POST "$U1_PRINTER/printer/print/start?filename=TowerLess_prime_test_64strips.gcode"
```

## 2. Mérés

Nyisd meg a `test_quick/map.svg` térképet. Minden mért csíknál nézd a bal alsó sarkot (türkiz kör): ha az első sor eleje hiányzik, a hiány hosszát mm-ben írd az `test_quick/results.csv` `gap_mm` oszlopába. Ha teli, 0.

Kezelések: `none` = gyári indulás, `dockF0`/`dockF2` = gyors dokk-prime +0/+2 mm, `dockS2` = gyári makróval, `part2` = darabon belüli +2 mm.

## 3. Kiértékelés

```bash
python3 u1_prime_experiment.py analyze --results test_quick/results.csv --uses naplo/gyors1_uses.csv
```

Kimenet: `calibration.json` (állásidő → plusz prime), és hogy szintenként melyik kezelés volt a legjobb.

## 4. Valódi modell

Szeletelj torony nélkül, majd:

```bash
python3 u1_towerless.py --cal test_quick/calibration.json modell.gcode
```

Az eredmény `modell_towerless.gcode`, mellette CSV minden fejcseréről. Kalibráció nélkül a program nem mért alapértékekkel fut, és ezt ki is írja.

## Ismert korlátok

- A gyors dokk-sor a gyári makrókból van összerakva, de ebben a sorrendben nyomtatás közben még nem futott.
- Az állásidő a G-kódból becsült (gyorsulás nélkül). A fejcsere ideje mért érték alapján 6 mp (lásd „Mért csereidő”).
- A tesztnyomatok ütemezése még 12 mp-es cserével készült, ezért a valódi állásidők rövidebbek lesznek a tervezettnél. A kiértékelés a napló mért állásidejét használja, ha megadod a `--uses` fájlt.
- A gyors dokk-prime ideje mért: kb. 8,6 mp cserénként (lásd „Az első tesztnyomat”).
- A kiértékelés elsőrendű modell: hiány hossza × vonal-keresztmetszet × 1,5 biztonság.
- Bekapcsolt toronnyal szeletelt fájlt a program visszautasít.

## Mért csereidő (u1_swaptime.py)

```bash
python3 u1_swaptime.py naplo/<név>_raw.csv --tower-box 212,0,271,62
```

Mérés: 2026-12-20, `assemble_1_PLA_1h37m.gcode` (toronnyal szeletelt, 4 × PLA, 67 fejcsere a fájlban, 100,5 perc nyomtatás). A napló 88,7 percet és 65 fejcserét fed le, mintavétel 0,5 mp:

| Mit | Medián | Átlag | Legkisebb–legnagyobb |
|---|---|---|---|
| Fejcsere, emeléstől visszaeresztésig (64 rendes csere) | 5,6 mp | 5,8 mp | 5,0–6,9 mp |
| Idő a toronynál a csere után | 10,7 mp | 12,2 mp | 10,1–24,0 mp |
| Egy csere teljes ára toronnyal | 17,2 mp | 18,8 mp | |

- A naplózott 88,7 percből 14,2 perc (16%) telt a toronynál.
- A 41,29 g anyagból 5,87 g (14%) ment a toronyba. Ez a G-kódból számolt érték, nem mérlegelt; ugyanez a számítás fejenként pontosan visszaadja a szeletelő összegeit.
- Egy fej két használata között 81–495 mp telt el (medián 211 mp).
- Egy csere 21 mp-ig tartott: ott a fej a dokk előtti kidobóhelyen (Y = 300,5) állt kb. 9 mp-et.

A torony helye a fájl beállításaiból (`wipe_tower_x = 214.5`, `wipe_tower_y = 14`) és a naplóból (X 218–254, Y 20–52) jön.

A cseremérő a fejhasználatok listáját is kiírja (`<név>_uses.csv`), ezt olvassa a kiértékelő `--uses` kapcsolója. A naplózó első változata a fej helyzetéből számolta a fejhasználatokat, és a 66-ból csak 41-et talált meg. A mostani a fejszám változásából számol, a valódi naplón 66-ot ad.

A 154 csíkos teszt a becslés szerint kb. 305 mp állásidőig ér, a 64 csíkos mérve 170 mp-ig. A 64 csíkos ezért csak kapuvizsga, a kalibrációhoz a 154 csíkos kell.

## Az első tesztnyomat (2026-12-20, 64 csík)

- A nyomat hiba nélkül lefutott: 63 fejcsere, 64 fejhasználat, a csíkok 16,8 perc alatt készültek el.
- Sima fejcsere (46 db): medián 6,1 mp (4,3–6,6).
- Gyors dokk-prime-mal (14 db): medián 14,7 mp (13,2–17,2). A dokk-prime tehát kb. 8,6 mp-et tesz hozzá egy cseréhez.
- Összevetés: toronnyal egy cserénél kb. 11 mp telt a toronynál. Időben a gyors dokk-prime cserénként kb. 2–3 mp-et nyer, a darabon belüli prime a torony teljes idejét.
- A mért csíkok valós állásideje 19–170 mp (rövid szint 19–30, közepes 49–81, hosszú 108–170 mp).
- A csíkok hiányainak lemérése még hátravan.

## 2. kör: torony és kidobás nélkül (előkészítve, még nem nyomtattuk)

```bash
python3 u1_prime_experiment.py gcode --round2 --template <torony nélküli U1 G-kód> --out test_round2
```

148 csík, ebből 48 mért, a csíkok becsülve 44 perc. A halvány csíkok csak az időt töltik ki, azokat nem kell mérni. A mért állásidők a valódi nyomatéhoz igazodnak: közepes szint kb. 50–65 mp, hosszú szint kb. 180–225 mp (a tornyos nyomat mediánja 211 mp volt).

| Kezelés | Mit csinál | Kidobott anyag |
|---|---|---|
| `none` | gyári indulás torony nélkül (viszonyítási alap) | 0 |
| `wipe` | csak kefés törlés a dokk előtt, kinyomás nélkül | 0 |
| `r5` | 5 mm csere-visszahúzás a 10 mm helyett | 0 |
| `jit` | előmelegítés 16 mp-cel a csere előtt a 30 mp helyett | 0 |
| `dockQ2` | gyorsított dokk-prime, +2 mm | 2 mm szál |
| `combo` | törlés + 5 mm visszahúzás + 16 mp előmelegítés | 0 |

Minden kezelés mind a négy fejen szerepel mindkét állásidő-szinten. A `none` kivételével ezek a kezelések még nem futottak a gépen.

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
