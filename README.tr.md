<div align="center">

# Fluke

**Bir alım satım stratejisi beceri mi, şans mı? Fluke denediğin her varyantı sayar, geleceği gören kuralları arar, maliyetleri düşer ve sonunda "şansla açıklanabilir" ya da "tek başına şansla açıklanamaz" der.**

[English](README.md) | Türkçe

[![CI](https://github.com/ayberkaarda/fluke/actions/workflows/ci.yml/badge.svg)](https://github.com/ayberkaarda/fluke/actions/workflows/ci.yml)
[![Lisans: Apache-2.0](https://img.shields.io/badge/lisans-Apache--2.0-blue.svg)](LICENSE)

**[Laboratuvarı aç](https://ayberkaarda.github.io/fluke/)**: Tarayıcında çalışır, kendi fiyat dosyan oradan dışarı çıkmaz.

<img src="docs/screenshots/tr/01-race.png" alt="Laboratuvardaki yarış: Her biri yazı tura atan bir kural olan 1.000 nokta, üç yıllık sonucuna göre dizilmiş. Birinci olan 668 numara +%136 yapmış. Ondan çıkan çizgi yeni verideki yerine iniyor: -%11 ve 560. sıra" width="900">

</div>

1.000 kural yazı tura atıyor, biri dâhi gibi duruyor. Yeni veride 560. sıraya düşüyor. Bu örneği, düşüş net görünsün diye yaklaşık 60 yapay piyasa arasından seçtik. *Başka bir piyasada dene* düğmesi kimsenin seçmediği birini gösterir.

> **Yatırım tavsiyesi değildir.** Fluke istatistik öğrenmek için bir araçtır. "Tek başına şansla açıklanamaz" bir tahmin değildir. "Şansla açıklanabilir" de ortada hiçbir şey olmadığını kanıtlamaz.

**Ne ölçüldü?** Ölçümler, doğru cevabı bilinen yapay piyasalarda yapıldı. Kötü çıkanlar da burada. Parantez içindekiler %95 aralıklarıdır.

| Soru | Ölçülen |
|---|---|
| Ortada yalnız şans varken sonuç ne sıklıkla şansa karşı çıkıyor? | 10 denemede %2,1 (2,0 ile 2,3 arası), 100 denemede %1,4, 1.000 denemede %0,7. Hedef en çok %5'ti |
| Denemeleri kimse saymazsa? | 10 denemede %25,0, 1.000 denemede %68,6 |
| Gerçek bir sinyal ne sıklıkla bulunuyor? | **Zayıf sinyaller kaçıyor.** On yıllık günlük getiri ve 10 denemeyle, gerçek Sharpe oranı 1 ise %14,3, 2 ise %93,9 |
| Denetleyici geleceğe bakan kuralları buluyor mu? | Başka birinin yazdığı 62 kuraldan 60'ını buldu, 59 temiz kuralda hiç yanlış alarm vermedi. **Kaçan ikisi hâlâ açık olan iki boşluğu gösteriyor** |
| Ağaç modelleri oynaklığı basit bir regresyondan iyi tahmin ediyor mu? | **Hiçbir zaman.** Dört piyasa türünün üçünde daha kötüydü, dördüncüde fark görülmedi |
| %90'lık aralıklar gerçekten %90 tutuyor mu? | Tüm barlarda %90,0. Bir piyasa türünün gerçek fırtınalarında ise yalnız **%84,6** |

Bütün tablolar, tasarımları ve tohumlarıyla birlikte [sonuçlarda](docs/results.md) duruyor.

**Bakmaya değer:**

- **Önce deneme yazılır.** `backtest` defteri atlayamaz: Kayıt, ilk sonuç ortaya çıkmadan diske iner. Kaç deneme yapıldığı kimsenin hafızasına kalmaz ([defter](docs/methods/ledger.md)).
- **Kontrol yoksa sonuç da yok.** Maliyet girilmediyse, geleceğe bakma kontrolü yapılmadıysa ya da defterde deneme eksikse sonuç yerine nedenini alırsın. Tip denetleyicisi de bunu görür ([sonuç](docs/methods/verdict.md)).
- **Gelecek değişir, geçmiş yerinde kalmalı.** Denetleyici fiyatları 100 yerde keser, sonrasını değiştirir ve eski sinyalleri karşılaştırır. Bir kuralın geleceğe baktığını kanıtlayabilir, bakmadığını asla ([denetleyici](docs/methods/leakage.md)).
- **Başkası sınadı.** Denetleyiciyle birlikte yazılan sızıntıların hepsi bulundu, ama bu pek bir şey söylemez. Bu yüzden başka biri, koda bakmadan 90 kural daha yazdı: 46 sıradan sızıntının 42'si bulundu, 37 temiz kuralda 2 yanlış alarm çıktı. Düzeltmelerden sonra 133 yeni kural yukarıdaki sayıları verdi ve denetleyici bu sonuç yüzünden değiştirilmedi ([kör testler](docs/methods/leakage.md#blind-test)).
- **İki çalışma yenilendi.** İncelemeler, hata oranlarının ve modellerin ilk çalışmasında yanlışlar buldu. Kod düzeltildi, iki çalışma da yeni tohumlarla ve önceden kaydedilen bir tasarımla baştan yapıldı. Eski sayılar da belgelerde duruyor ([modeller](docs/results.md#models), [hata oranları](docs/results.md#how-often-the-verdict-is-wrong)).
- **Birbirini tutması gereken iki motor.** Çalışmaları Python ve Numba yürütür, sayfada TypeScript çalışır. Sinyaller, getiriler ve gerçeklik sınamasının p değerleri son bitine kadar aynıdır, gerisi 1e-11 içinde kalır ([nasıl karşılaştırılıyor](docs/methods/browser-engine.md#how-the-two-engines-are-compared)).

Belgeler İngilizcedir.

## Özellikler

- **Cevabı bilinen piyasalar.** Rastgele yürüyüşten sakin ve fırtınalı dönemlere kadar dört tür. İstersen içine Sharpe oranı belli bir sinyal gizlersin ([piyasalar](docs/methods/markets.md)).
- **Kendi fiyatların,** bir CSV dosyasından. Yinelenen satırlar, boşluklar ve sıçramalar listelenir, hiçbir şey doldurulmaz. Aynı güne iki ayrı fiyat, satır numarasıyla birlikte hatadır.
- **Bir motor.** Sinyal her zaman bir sonraki bardan itibaren geçerlidir. Komisyon, makas ve kayma düşülür. Bu kaydırmayı kapatan bir seçenek yoktur ([ADR-0001](docs/adr/0001-position-on-the-next-bar.md)).
- **Deneme defteri.** Sağlama zinciri olan tek bir dosya. Hangi barların daha önce son sınav için kullanıldığını da bilir.
- **Sırası değişmeyen dört düzeltme:** geleceğe bakma, maliyet, deneme sayısı, yeni veri. Her biri sonucu öncesi ve sonrasıyla gösterir.
- **Karar veren iki test:** White'ın gerçeklik sınaması ve düzeltilmiş Sharpe oranı. Aşırı uyum olasılığı yalnız gösterilir. Yöntemler anlaşamazsa sonuç bunu söyler ([istatistik](docs/methods/statistics.md)).
- **Sınırını bilen tahminler.** Oynaklık, bir sonraki hareket için bir aralık ve "fikrim yok" diyebilen bir yön tahmini. Hepsi basit yöntemlerin yanında durur ([modeller](docs/methods/models.md)).
- **Tarayıcıda bir laboratuvar.** Altı yeri var: tek kural, yarış, kendin kur, tahmin oyunu, tahmin sayfası ve kendi fiyatların. Türkçe ve İngilizce. Klavye ve fareyle çalışır, tarayıcı testlerinde axe ile denetlenir.

Bu sürümde olmayanlar: tek testte birden çok enstrüman, bir saatten kısa barlar, canlı fiyat, emir göndermek ve her türlü tavsiye.

## Mimari

```mermaid
flowchart TB
  subgraph Python["Python paketi, src/fluke"]
    DATA["Piyasalar<br/>data"]
    RULE["Stratejiler<br/>strategies"]
    LEDGER[("Deneme defteri<br/>honesty/ledger")]
    ENGINE["Maliyetli motor<br/>engine"]
    LEAK["Geleceğe bakma denetleyicisi<br/>honesty/leakage"]
    STATS["Gerçeklik sınaması,<br/>düzeltilmiş Sharpe oranı<br/>honesty"]
    VERDICT["Sonuç ya da neden<br/>honesty/verdict"]
    MODELS["Tahminler<br/>models"]
  end
  STUDIES["Çalışmalar<br/>studies"]
  GOLDEN[("Ortak soru ve cevaplar<br/>golden")]
  LAB["Tarayıcıdaki laboratuvar<br/>lab"]

  DATA --> LEAK
  RULE --> LEAK
  RULE --> ENGINE
  DATA --> ENGINE
  ENGINE -- "denemeler, sonuçtan önce" --> LEDGER
  LEDGER -- "bütün denemeler" --> STATS
  ENGINE --> STATS
  LEAK --> VERDICT
  STATS --> VERDICT
  MODELS -- "strateji olarak" --> ENGINE
  VERDICT -- "binlerce kez sorulur" --> STUDIES
  VERDICT -- "cevaplar" --> GOLDEN
  GOLDEN -- "aynı çıkmalı" --> LAB
```

**Bir stratejinin başına ne gelir?**

```mermaid
sequenceDiagram
  participant Y as Sen
  participant D as Denetleyici
  participant L as Defter
  participant E as Motor
  participant V as Sonuç
  Y->>D: strateji ve fiyatlar
  D->>D: geleceği 100 yerde değiştirir
  D-->>V: sızıntı var ya da bulunmadı
  Y->>E: aynı strateji, maliyetle
  E->>L: her varyant
  L-->>E: yazıldı
  E-->>L: sonuçlar
  L-->>V: çalışmanın bütün denemeleri
  V->>V: geleceğe bakma, maliyet, denemeler
  opt son dönem verildiyse ve sonuç mümkünse
    V->>L: açıldı, bir kez
    V->>E: yeni barlar, teker teker
  end
  V-->>Y: şansla açıklanabilir, tek başına şansla açıklanamaz ya da sonuç yok ve nedeni
```

Laboratuvarda aynı parçaların TypeScript hâli ayrı bir iş parçacığında çalışır, böylece hesap sürerken sayfa donmaz ([tarayıcı motoru](docs/methods/browser-engine.md)).

## Ekran görüntüleri

Derlenmiş laboratuvardan, gerçek motorla ve penceresiz bir tarayıcıda alındı. Bütün piyasalar yapaydır.

### Tek kural

Bir kural üç yılda +%155 yapıyor. Yalnız şansın çalıştığı 1.000 piyasanın hiçbiri bunu geçemiyor. Bu piyasayı, dört düzeltmeyi iyi gösterdiği için yaklaşık 1.000 piyasa arasından seçtik.

![+%155'te biten yükselen bir eğri, yeni veri için kapalı bir alan ve altında hepsi bu sonucun gerisinde kalan 1.000 şans noktası](docs/screenshots/tr/02-one-rule.png)

### Geleceğe bakma

İlk düzeltme. Kural 94. günde "yukarı" dedi. O günden sonraki fiyatlar silinince "aşağı" diyor. Demek ki onları kullanmış.

![83. günden 94. güne iki sıra üçgen. Tüm fiyatlarla sonuncusu yukarı, fiyatlar 94. günde bitince aşağı bakıyor](docs/screenshots/tr/03-look-ahead.png)

### Deneme sayısı

Aynı kural geleceği görmeden ve maliyetle +%32'de kalıyor. 84 ayarın en iyisiydi. 84 ayar denenince şans, 1.000 piyasanın 509'unda daha iyisini buluyor.

![Geriye kalan eğri +%32'de, şansın beyaz alanı içinde bitiyor. Altta 1.000 noktanın yarısı kuralın üstünde](docs/screenshots/tr/04-tries.png)

### Öteki sonuç

Bu piyasaya bir sinyal gizledik ve kural onu buldu. Ayakta kaldığı için böyle 60 piyasa arasından seçildi. Çoğu ayakta kalmaz.

![Sonuç: Tek başına şansla açıklanamaz. Üç p değeri, eski ve yeni veride şansın alanını aşan bir eğri ve 1.000 noktadan kuralı geçen 4 nokta](docs/screenshots/tr/05-skill.png)

### Beceri mi, şans mı?

Beş piyasa, tek soru. Sonra cevap ve kararı veren sayılar gelir.

![Yanlış tahminden sonra oyun: Cevap şans. Kural 200 yazı turanın en iyisiydi, şans 1.000 piyasanın 176'sında bunu geçti](docs/screenshots/tr/06-guess.png)

### Kendi kuralını kur

Denediğin her ayar sayılır, vazgeçtiklerin de. Bu piyasayı kimse seçmedi.

![Kural kurma sayfası: 21 deneme sayıldı, sonuç şansla açıklanabilir, altta bu kadar ayarla şansın vardığı yer](docs/screenshots/tr/07-build.png)

### Kendi fiyatların

Dosya tarayıcıda okunur, hiçbir yere gönderilmez. Son bölüm sen açana kadar kapalıdır ve bir kez açılır. Resimdeki dosya uydurmadır.

![2.500 günlük bir CSV dosyası hazır. Yinelenen bir satır ve bir sıçrama listelenmiş, son 1.000 gün kapalı](docs/screenshots/tr/08-prices.png)

### Tahmin

Haftalık barlardan oluşan yapay bir piyasa. Tohumu, hiçbir sonuç görülmeden belirlendi. Aralıklar söz verilenden biraz daha seyrek tuttu: 1.000 haftada 900 yerine 882, 950 yerine 927 kez. Yönde model, hep "yukarı" demekten iyi değil: Her hafta cevaba zorlanınca 512 kez haklı çıktı, hep "yukarı" demek ise 516 kez tuttu. 258 haftada görüşü vardı, 138'i doğru çıktı.

![Tahmin sayfası şunu söylüyor: Ne kadar, neredeyse. Ne yöne, yazı turaya karşı belirgin bir üstünlük yok. Altta aralıklar, gerçekleşenler ve sakin, olağan, fırtınalı haftalarda ne kadarının tuttuğu](docs/screenshots/tr/13-forecast.png)

### Çizgilerle yarış

Yukarıdaki yarışın aynısı, gün gün.

![Üç yıl boyunca dağılan 1.000 çizgi. Birinci hepsini geride bırakıyor, yeni veride yine aralarına düşüyor](docs/screenshots/tr/09-race-paths.png)

### Küçük ekranda

<p>
<img src="docs/screenshots/tr/10-phone-rule.png" alt="Telefon genişliğinde tek kural: Dört düzeltme alt alta, +%155'ten yeni veride -%4'e" width="270" align="top">
<img src="docs/screenshots/tr/11-phone-race.png" alt="Telefon genişliğinde yarış" width="270" align="top">
<img src="docs/screenshots/tr/12-phone-build.png" alt="Telefon genişliğinde kural kurma sayfası ve sonucu" width="270" align="top">
</p>

## Komut satırı

Gerçek bir oturum. Komut satırı yalnız İngilizce konuşur. İlk kural, fiyat ortalamanın altındayken yükselişe, üstündeyken düşüşe oynar. Ortalama bütün seriden alındığı için kural sonradan gelecek fiyatları biliyor.

```python
# cheap.py
import numpy as np


def signal(bars):
    return np.where(bars.close < bars.close.mean(), 1.0, -1.0)
```

```python
# my_strategy.py
from fluke.strategies import Momentum

strategy = Momentum(lookbacks=(5, 10, 20, 40, 60, 120))
```

```console
$ uv run fluke data synthetic --weather clusters --signal momentum --sharpe 1.5 --folder .
synthetic-clusters-0-c679b6d0: 2520 bars from 2000-01-03 to 2009-08-28
  kept as synthetic-clusters-0-c679b6d0.parquet

$ uv run fluke check cheap.py --market synthetic-clusters-0-c679b6d0.parquet
synthetic-clusters-0-c679b6d0: leak
  1 variants over 2520 bars, 411 runs, 25 changes of the signal
  first: the signal of variant 0 at bar 0 changes by 2 with the bars from 491 on (future taken away)
  largest: the signal of variant 0 at bar 0 changes by 2 with the bars from 491 on (future taken away)
  If a value of the rule lies exactly at its threshold, rounding alone can do this. Round the
  value to 9 digits before the comparison and check again: a rule that really looks ahead
  still does

$ uv run fluke run my_strategy.py --market synthetic-clusters-0-c679b6d0.parquet \
    --ledger study.ledger --fee 0.001 --spread 0.0005 --slippage 0.1 --report report.json
Verdict: consistent with luck
  variant 2 of momentum, 2519 returns, 6 trials in the study
Annual Sharpe ratio, with an interval of 90 % that ignores the selection:
  look-ahead: 1.31 (0.78 to 1.83) -> 1.31 (0.78 to 1.83)
    No use of later bars was found, so nothing is taken off. That is no proof.
  costs: 1.31 (0.78 to 1.83) -> 0.74 (0.17 to 1.31)
    Fees, spread and slippage change the Sharpe ratio by -0.57.
  number of trials: 0.74 (0.17 to 1.31) -> 0.00 (-0.57 to 0.57)
    The best of 6 trials, worth 3.7 independent ones, shows a Sharpe ratio of about 0.74 by luck alone.
Methods, where at most 0.05 speaks against luck:
  reality check: 0.097
  deflated Sharpe ratio: 0.497
```

**Bu sonuç bir şeyi kaçırıyor.** Piyasada 20 barlık, Sharpe oranı 1,5 olan gizli bir sinyal var ve 2 numaralı varyant tam da onu izleyen kural. Maliyet neredeyse yarısını götürüyor, kalanı da burada şansın gösterdiğinden fazla değil. Yanlış sonucun az olmasının bedeli bu.

| Komut | Ne yapar |
|---|---|
| `fluke data synthetic`, `csv`, `french`, `show` | fiyat üretir, denetler ya da indirir ve hakkında bilineni söyler |
| `fluke check DOSYA` | geleceği kullanan sinyalleri arar |
| `fluke run DOSYA` | bütün varyantları sınar ve sonucu verir. `--final` yeni barlar ekler, bunlar yalnız bir kez yenidir |
| `fluke report DOSYA` | `run --report` ile saklanan sonucu gösterir, hiçbir şeyi yeniden çalıştırmaz |
| `fluke race` | 1.000 yazı tura, en iyisi ve onun yeni verideki sırası |
| `fluke forecast volatility`, `direction` | modelleri basit yöntemlerle karşılaştırır |
| `fluke study` | yayımlanan çalışmaları listeler ve istediğini baştan yapar |
| `fluke bench` | motorun hızını ölçer |

## Teknolojiler

| Parça | Yer | Neyle yazıldı |
|---|---|---|
| Paket ve komut satırı | [`src/fluke`](src/fluke) | Python 3.13, NumPy, Numba, SciPy, PyArrow, Pydantic, Typer |
| Modeller | [`src/fluke/models`](src/fluke/models) | scikit-learn, LightGBM |
| Çalışmalar | [`studies`](studies) | Python ve Polars. Tasarımlar TOML, sonuçlar JSON |
| Laboratuvar | [`lab`](lab) | TypeScript, React, Vite, Tailwind CSS, Comlink, Zod. Grafikler canvas üzerine çizilir |
| Testler | [`tests`](tests), [`lab/e2e`](lab/e2e) | pytest, Hypothesis, mypy, Ruff, Vitest, Playwright, axe |

Bütün sürümler sabittir ve [docs/versions.md](docs/versions.md) içinde yazar.

## Hızlı başlangıç

**Bak.** [Laboratuvarı aç](https://ayberkaarda.github.io/fluke/) ve *Gerçeği göster* düğmesine bas.

**Kullan.** Gereken: [uv](https://docs.astral.sh/uv/) 0.13.9. Python'u da o getirir.

```sh
git clone https://github.com/ayberkaarda/fluke.git
cd fluke
uv sync --locked
uv run fluke race
```

Sonra yukarıdaki oturumu izle. Strateji, her bar için -1 ile 1 arasında bir sayı döndüren `signal(bars)` fonksiyonu olan bir Python dosyasıdır. Kendi fiyatların için `uv run fluke data csv prices.csv` yaz. Dosyada `date` ve `close` sütunları olmalı.

**Geliştir.** Ayrıca gerekenler: Node.js 26.15.1, pnpm 12.30.1 ve [just](https://just.systems) 1.60.0.

```sh
just setup                       # iki dilin kilitli paketlerini kurar
pnpm --dir lab exec playwright install chromium-headless-shell firefox
pnpm --dir lab dev               # laboratuvarı bilgisayarında başlatır
```

## Ölçümler

6 çekirdekli, 12 iş parçacıklı AMD Ryzen 5 7600, 32 GB, Windows 11.

| Ne | Hedef | Ölçülen |
|---|---|---|
| Sinyal yokken yanlış sonuç: 10, 100 ve 1.000 deneme | en çok %5 | %2,1, %1,4 ve %0,7 |
| Yalnız gerçeklik sınaması, 10 deneme | hedef yok | %5,0 (4,7 ile 5,3 arası), **%5'in üstü dışlanamıyor** |
| Bulunan sızıntılı stratejiler | 12'de 12 | kendi örneklerinde 21'de 21, başkasınınkilerde 62'de 60 |
| Yanlış alarm verilen temiz stratejiler | 12'de 0 | kendi örneklerinde 20'de 0, başkasınınkilerde 59'da 0 |
| Modellerin %90'lık aralıkları, tüm barlar | %88 ile %92 arası | dört piyasa türünün her birinde %90,0 |
| 50.000 barda 10.000 varyant, 12 iş parçacığı | en çok 10 sn | 3,4 sn (2,6 ile 4,8 arası), 0,7 saniyelik derleme hariç |
| Laboratuvarın ilk yüklemesi, sıkıştırılmış | en çok 250 KB | Sitenin bütün dosyaları 203 KB |
| Tarayıcıda 1.000 kurallık yarış | orta sınıf bir dizüstünde saniyede 60 kare | bu bilgisayarda 60, işlemci dörtte bire yavaşlatılınca 55. **Dizüstünde denenmedi** ([ayrıntı](docs/results.md#speed-of-the-lab)) |

<details>
<summary>Gerçek bir sinyal ne sıklıkla bulunuyor?</summary>

Gizlenen sinyal için "tek başına şansla açıklanamaz" sonucu, 10 deneme ve maliyetle:

| Gerçek Sharpe oranı | 500 getiri | 1.250 | 2.500 | 5.000 |
|---|---:|---:|---:|---:|
| 0,5 | %1,4 | %1,2 | %0,8 | %0,7 |
| 1,0 | %5,2 | %8,6 | %14,3 | %26,4 |
| 1,5 | %13,0 | %31,3 | %61,4 | %89,9 |
| 2,0 | %30,4 | %68,9 | %93,9 | %99,9 |
| 3,0 | %73,6 | %98,7 | %100,0 | %100,0 |

0,5'lik bir oran neredeyse hiç bulunmaz. Daha çok bar da işe yaramaz, çünkü maliyet yaklaşık yarısını götürür.

</details>

### Gerçek getiriler

Biri, bilinen 72 kuralı ABD'nin on sektör portföyünde deniyor ve maliyetten sonraki 720 sonucun en iyisini alıyor.

| | 1926-1989 | 1990-Ekim 2026 |
|---|---|---|
| Aramadaki en iyi Sharpe oranı, maliyetten sonra | 1,16 | 0,71 |
| Aynı portföyü o sürede elde tutmak | 0,67 | 0,66 |
| Birincinin son dönemdeki oranı, yeni veride | 1,30, p = 0,00004 | 0,22, p = 0,23 |
| Sonuç | tek başına şansla açıklanamaz | şansla açıklanabilir |

Birinci sonuç, bunu birinin kazanabileceği anlamına gelmez: O yıllarda işlem yapmak burada varsayılandan çok daha pahalıydı, birçok hisse her gün işlem görmüyordu ve bu getiriler onlarca yıldır taranıyor. İkinci sonuç da ortada hiçbir şey olmadığını söylemez. [Çalışma](docs/results.md#well-known-rules-on-real-returns) ikisini 1.000 şans dünyasıyla karşılaştırır ve neyi ayırt edemediğini listeler.

## Testler

```sh
just check      # golden dışında aşağıdakilerin hepsi, sırayla
just lint       # paketin biçimi, lint ve tipleri
just tests      # paketin testleri
just bounds     # aynı testler, derlenmiş kodda sınır denetimiyle
just lab        # laboratuvarın tipleri, lint, birim testleri ve derlemesi
just e2e        # derlenmiş laboratuvar, Chromium ve Firefox'ta, penceresiz, gerçek motorla
just site       # yayımlanacak site: dosyaları, tahmini, iki dili, ağ olmadan da
just golden     # tarayıcı motorunun bütün cevaplarını yeniden hesaplar, dakikalar sürer
```

`just python`, `lint` ile `tests` demektir. Python testleri üç süreçte çalışır. Sayıyı `FLUKE_WORKERS` ile değiştirirsin.

Testler başka şeylerin yanında şunlara da bakar: 1 ve 12 iş parçacığı aynı bitleri veriyor mu, 60 basamakla hesaplayan sade bir Python motoru aynı sonucu buluyor mu, makalelerdeki örnekler tutuyor mu, projenin herhangi bir metni tavsiye veriyor mu?

## CI

- **python:** yan yana üç iş, `lint`, `tests` ve `bounds`. Her biri Linux ve Windows'ta.
- **lab:** tipler, lint, birim testleri ve derleme, Linux ve Windows'ta.
- **browser:** axe ile tarayıcı testleri ve sitenin yayımlanacak hâline bir bakış, Linux ve Windows'ta.
- **supply-chain:** bütün geçmişte sızmış anahtarlar, bilinen açıklar, riskli ayarlar.
- **pages:** bütün kontroller geçince main dalındaki laboratuvarı GitHub Pages'e koyar.
- **release:** sürüm etiketi gelince her şeyi yeniden derler, paketleri iki sistemde dener ve bir insanın yayımlayacağı bir taslak hazırlar.

## Güvenlik notları

- **`fluke check` ve `fluke run` dosyanı senin bütün yetkilerinle çalıştırır.** Kum havuzu yoktur. Kendin başlatmayacağın bir dosyayı denetleme.
- **Sayfadan hiçbir şey çıkmaz.** İçerik güvenliği politikası başka hiçbir adrese izin vermez. Hesap, çerez ve ziyaretçi istatistiği yoktur.
- **Dosyalar düşman girdi sayılır.** CSV dosyaları ve indirilenler için boyut ve biçim sınırları vardır. İçlerindeki metin asla sayfa koduna dönüşmez.
- **Hiçbir fonksiyon model dosyası almaz.** LightGBM, özel hazırlanmış bir dosyayı okurken belleğinin dışına yazabilir. Bu yüzden Fluke yalnız kendi eğittiği modelleri kullanır ([kabul edilen açık](docs/versions.md#accepted-advisories)).
- **Defter unutmaya karşı korur, hileye karşı değil.** Sağlamalarında gizli bir şey yoktur ve her deneme için yeni bir defter açmanı kimse engelleyemez ([neyi zorlayamaz](docs/methods/ledger.md#what-it-cannot-enforce)).

## Veri ve koşulları

Depoda ve sitede yalnız yapay fiyatlar ve türetilmiş sayılar bulunur.

- **Kenneth R. French veri kütüphanesi.** `uv run fluke data french` koşulların nerede olduğunu gösterir. Yalnız `--accept-terms` ile ve depo dışındaki bir klasöre indirir. Kütüphane istatistik, grafik ve şekle izin verir, veriyi yeniden dağıtmaya vermez. Getirilerin hakkı © Eugene F. Fama ve Kenneth R. French.
- **Kendi fiyatların** bilgisayarında kalır. Onları kullanma hakkı senin sorumluluğundadır.
- **Binance'in açık verisine** bakıldı ve koşulları yüzünden kullanılmadı.

Neyin ne zaman okunduğu [docs/data.md](docs/data.md) içinde yazar.

## Proje durumu

Sürüm 1.0.0. Değişiklikler [CHANGELOG.md](CHANGELOG.md) dosyasında.

| Aşama | Kapsam | Durum |
|---|---|---|
| 0 | İki dilin derlemeleri, CI, kararlar, veri koşulları | Bitti |
| 1 | Piyasalar ve motor | Bitti |
| 2 | Deneme defteri ve geleceğe bakma denetleyicisi | Bitti |
| 3 | İstatistik, sonuç, hata oranları | Bitti |
| 4 | Modeller ve çalışmaları | Bitti |
| 5 | Tarayıcı motoru | Bitti |
| 6 | Laboratuvar | Bitti |
| 7 | Gerçek getirilerle çalışma, raporlar, yayım | Bitti |

### Bilinen sınırlar

- **Zayıf sinyallere şans denir.** Sonuç bilerek katıdır. Birbirinden çok farklı denemeler onu daha da katılaştırır: Defterde yüz deneme daha varken, oranı 2 olan sinyallerin %68,9'unu değil %4,0'ını buldu ([kullanıcının bütün yolu](docs/results.md#the-whole-way-of-a-user)).
- **Hata oranları bu yapay piyasalar için geçerlidir.** Gerçek piyasalarda buradaki hiçbir üretecin bilmediği özellikler var.
- **Hafızası çok uzun getiriler onu fazla emin yapar.** Her biri öncekinin %97'sini taşıyan 500 getiride, tek denemenin sonucu %8,7 oranında yanlıştı.
- **Denetleyicinin bilinen iki boşluğu var.** Hazır piyasaların hiçbirinde geri dönen bir sıçrama ya da tatil günü yok. Yalnız orada geleceğe bakan bir kural gözden kaçabilir. Bunları içeren bir piyasayı `--market` ile ver.
- **Deftere girmeyen denemeler bilinmez.** Aynı fiyatların grafiğine bakarken gelen bir fikir de bilinmez.
- **Motor basittir.** Tek enstrüman, kapanış fiyatından işlem. Faiz, temettü ve açığa satışta ödünç alma bedeli yok.
- **Laboratuvar unutur.** Defteri sayfanın belleğindedir ve sayfayla birlikte gider.
- **Denenmedi:** Safari, gerçek bir telefon, ekran okuyucu ve macOS.

## Klasörler

```text
fluke/
├── src/fluke/
│   ├── data/        Yapay piyasalar, CSV dosyaları, French kütüphanesi, saklama
│   ├── strategies/  Hazır kurallar ve seninkini yükleyen kod
│   ├── engine/      Sinyalden sonuca, maliyetle
│   ├── honesty/     Defter, geleceğe bakma denetleyicisi, istatistik, sonuç
│   ├── validate/    Zamanda çakışmayan bölümler
│   └── models/      Oynaklık, aralık ve yön
├── studies/         Çalışmaların tasarımları, programları ve sonuçları
├── golden/          İki motorun ortak soru ve cevapları
├── lab/             Laboratuvar, TypeScript motoru ve tarayıcı testleri
├── tests/           Paketin testleri
└── docs/            Yöntemler, sonuçlar, kararlar, veri koşulları
```

## Belgeler

Hepsi İngilizcedir.

| Belge | İçinde ne var |
|---|---|
| [docs/results.md](docs/results.md) | Her hedef, ölçülen değeri ve bütün çalışmalar |
| [docs/methods/verdict.md](docs/methods/verdict.md) | Ne zaman sonuç çıkar, dört adım ve sonucun bilmedikleri |
| [docs/methods/statistics.md](docs/methods/statistics.md) | Formüller, makaleleri, seçimler ve zayıf yanlar |
| [docs/methods/leakage.md](docs/methods/leakage.md) | Geleceğe bakma denetleyicisi, bulamadıkları ve iki kör test |
| [docs/methods/ledger.md](docs/methods/ledger.md) | Ne deneme sayılır, ne zorlanamaz |
| [docs/methods/engine.md](docs/methods/engine.md) | Sinyalden sonuca, maliyetler, ölçüler |
| [docs/methods/markets.md](docs/methods/markets.md) | Yapay piyasalar, şans dünyaları ve dosya denetimleri |
| [docs/methods/models.md](docs/methods/models.md) | Tahminler, arındırılmış bölümler, ayarlama |
| [docs/methods/browser-engine.md](docs/methods/browser-engine.md) | Laboratuvarın motoru ve Python'dan ayrıldığı yerler |
| [docs/adr](docs/adr) | Kararlar: [0001](docs/adr/0001-position-on-the-next-bar.md) pozisyon bir sonraki barda, [0002](docs/adr/0002-two-engines.md) iki motor, [0003](docs/adr/0003-synthetic-markets-as-ground-truth.md) doğruyu bilen yapay piyasalar, [0004](docs/adr/0004-no-recommendations.md) tavsiye yok, [0005](docs/adr/0005-prices-are-not-redistributed.md) fiyatlar dağıtılmaz, [0006](docs/adr/0006-name.md) isim |
| [docs/data.md](docs/data.md) | Fiyat kaynakları ve koşulları |
| [docs/DECISIONS.md](docs/DECISIONS.md), [docs/BACKLOG.md](docs/BACKLOG.md) | Küçük kararlar ve kapsam dışı fikirler |

## Lisans

Apache-2.0, bkz. [LICENSE](LICENSE). [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) laboratuvardaki başkalarına ait işleri listeler. French kütüphanesinin fiyatları bu lisansın kapsamında değildir.
