# 🚌 સ્કૂલ બસ એલર્ટ

બસ તમારા સ્ટોપથી **150 મીટરની અંદર** આવે ત્યારે ફોન પર મોટા અવાજ સાથે **"બસ આવી ગઈ!"** નોટિફિકેશન આવે છે.

- સ્ક્રિપ્ટ **GitHub Actions** પર (ક્લાઉડમાં) ચાલે છે. ફોનમાં કંઈ ચાલુ રાખવાની જરૂર નથી.
- ફોનમાં ફક્ત **ntfy** એપ જોઈએ. તે WhatsApp ની જેમ નોટિફિકેશન લે છે અને બહુ ઓછી બેટરી વાપરે છે.
- સોમથી શનિ, **સવારે 7:00–9:00** અને **બપોરે 12:00–2:00** વચ્ચે **દર 1 સેકન્ડે** બસ ચેક કરે છે.
  GitHub ક્યારેક મોડું શરૂ કરે છે, તેથી job 30 મિનિટ વહેલું (6:30 / 11:30) શરૂ થઈને સમય થવાની રાહ જુએ છે.
- નોટિફિકેશન મોકલ્યા પછી બંધ થઈ જાય છે. બસ ન આવે તો સમય-ગાળો પૂરો થતાં (9:00 / 2:00) બંધ થાય છે.
- GPS ડેટા 10 મિનિટથી જૂનો હોય તો ખોટું એલર્ટ નથી મોકલતી.
- ખર્ચ: **₹0**

---

## એક વખતનું સેટઅપ (લગભગ 10 મિનિટ)

### પગલું 1: ફોનમાં ntfy

1. Play Store માં **ntfy** શોધીને install કરો. ડેવલપરનું નામ "Philipp Heckel" છે.
2. એપ ખોલીને નીચે **+** દબાવો.
3. Topic માં એક ગુપ્ત નામ લખો, જેમ કે `bus-k7p3x9q2m4`. આ નામ ક્યાંક લખી રાખો.
   ⚠️ આ નામ જેને ખબર હોય તે તમને નોટિફિકેશન મોકલી શકે, તેથી કોઈને ન આપો.
4. **Subscribe** દબાવો.
5. ફોનના Settings → Apps → ntfy → Battery માં **Unrestricted** કરો, જેથી નોટિફિકેશન મોડું ન આવે.

### પગલું 2: ફાઇલો GitHub પર મૂકો

`D:\OfficeWork\Python\bus-tracking` ફોલ્ડરમાં આ ફાઇલો આ રીતે હોવી જોઈએ:

```
bus-tracking\
├── bus_alert.py
├── README.md
└── .github\
    └── workflows\
        └── bus-alert.yml
```

પછી તે ફોલ્ડરમાં Command Prompt ખોલીને નીચેના commands ચલાવો:

```bash
git add .
```

```bash
git commit -m "Add school bus alert"
```

```bash
git push
```

### પગલું 3: GitHub માં 4 Secrets ઉમેરો

github.com/dbhatiya/bus-tracking ખોલો → **Settings** → ડાબી બાજુ **Secrets and variables** → **Actions** → **New repository secret**. આ ચાર secrets એક પછી એક ઉમેરો:

| Name | Secret (value) |
|---|---|
| `BUS_LINK` | `https://gpsv1.msbtrack.com/LiveTrack/Index?TD=6DFR2JWXUGFQ2JRXUAFQ28YX` |
| `STOP_LAT` | `22.454501` |
| `STOP_LON` | `70.026556` |
| `NTFY_TOPIC` | પગલા 1 માં બનાવેલું ગુપ્ત topic નામ |

Secrets બીજા કોઈને દેખાતાં નથી, તમને પણ પાછાં નહીં દેખાય. સ્ક્રિપ્ટ log માં તમારું કે બસનું લોકેશન છાપતી નથી.

### પગલું 4: ટેસ્ટ કરો

1. Repository માં **Actions** ટૅબ ખોલો. પૂછે તો "I understand… enable" દબાવો.
2. ડાબી બાજુ **School bus alert** → જમણી બાજુ **Run workflow** → mode = **test** → **Run workflow**.
3. 30–60 સેકન્ડમાં ફોન પર **"🚌 ટેસ્ટ નોટિફિકેશન"** આવવું જોઈએ. ✅

બસ પર નજર તરત ચાલુ કરવી હોય તો mode = **watch** પસંદ કરીને Run workflow દબાવો.

બસ, સેટઅપ પૂરું! હવે દરરોજ સવારે આપમેળે ચાલશે.

---

## Repository public કે private?

| | Public | Private |
|---|---|---|
| GitHub Actions મિનિટ | અમર્યાદિત, મફત | મહિને 2000 મિનિટ મફત |
| આ સેટઅપ માટે | ✅ ક્યારેય ખૂટશે નહીં | રોજ 2 વખત, ~100–300 મિનિટ × 26 દિવસ = 2600–7800 મિનિટ. ❌ ચોક્કસ ખૂટશે |
| તમારું લોકેશન / લિંક | Secrets માં છે, કોઈને દેખાતું નથી | Secrets માં છે |

**ભલામણ: Public.** ફક્ત કોડ બધાને દેખાશે, તમારું ઘર, લિંક કે topic નહીં.
Private રાખશો તો પણ પૈસા નહીં કપાય. મિનિટ ખૂટે તો GitHub મહિનાના બાકીના દિવસો માટે job ચલાવવાનું બંધ કરી દેશે. (Settings → Billing માં "Spending limit" $0 જ રાખજો, તે default છે.)

Public કરવા: Settings → General → નીચે **Danger Zone** → Change visibility → Public.

---

## સમય કે અંતર બદલવું હોય તો

`.github/workflows/bus-alert.yml` ફાઇલમાં:

- **ચેક કરવાનો સમય**: `ACTIVE_HOURS` માં `07:00-09:00,12:00-14:00` (IST) બદલો.
- **job શરૂ થવાનો સમય**: `cron: "0 1 * * 1-6"` અને `cron: "0 6 * * 1-6"`. સમય UTC માં છે, IST માંથી 5:30 બાદ કરો. `ACTIVE_HOURS` બદલો તો cron પણ તે સમયથી ~30 મિનિટ વહેલો રાખો.
  ઉદાહરણ: 6:15 IST = 00:45 UTC → `"45 0 * * 1-6"`. `1-6` એટલે સોમ–શનિ, `1-5` એટલે સોમ–શુક્ર.
- **અંતર**: `ARRIVE_RADIUS_M: "150"`
- **"બસ 1 કિમી દૂર છે" વાળી વહેલી ચેતવણી પણ જોઈતી હોય તો**: `NEAR_RADIUS_M: "1000"`

ફેરફાર કરીને `git commit` અને `git push` કરો.

## ધ્યાન રાખવાની વાતો

- **ફોન switch off હોય** તો કોઈ નોટિફિકેશન નહીં આવે. ફોન ચાલુ થતાં જ ntfy બાકી રહેલાં નોટિફિકેશન બતાવી દેશે. સ્ક્રીન બંધ કે લૉક હોય તો કોઈ વાંધો નથી.
- GitHub 60 દિવસ સુધી repo માં કોઈ ફેરફાર ન થાય તો schedule બંધ કરી દે છે. workflow દરરોજ પોતાને ફરી enable કરે છે. છતાં GitHub તરફથી "scheduled workflow disabled" નો email આવે તો Actions ટૅબમાં જઈને **Enable workflow** દબાવો.
- સ્કૂલ નવી ટ્રેકિંગ લિંક આપે તો ફક્ત `BUS_LINK` secret બદલો.
- ટ્રેકિંગ કંપની પોતાની વેબસાઇટ બદલે તો સ્ક્રિપ્ટમાં સુધારો કરવો પડી શકે. Actions ટૅબમાં લાલ ❌ દેખાય તો log જુઓ.

## પોતાના કોમ્પ્યુટર પર ચલાવવી હોય તો (વૈકલ્પિક)

```bash
python bus_alert.py --link "https://gpsv1.msbtrack.com/LiveTrack/Index?TD=6DFR2JWXUGFQ2JRXUAFQ28YX" --lat 22.454501 --lon 70.026556 --arrive 150 --near 0 --interval 5 --topic તમારું-topic
```

બધા વિકલ્પો જોવા માટે `python bus_alert.py --help` ચલાવો.
