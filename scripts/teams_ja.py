"""チーム名の日本語表記と照合。
各行: 日本語表記 | 日本語の別名（ハンデ表の貼り付け照合用、カンマ区切り） | 英語表記（カンマ区切り）
辞書に無いチームは英語名のまま表示される（ここに1行足せば日本語になる）。
"""
import difflib
import re
import unicodedata

_RAW = """
アーセナル||Arsenal
アストンヴィラ|ヴィラ,Aヴィラ,アストン・ヴィラ,アストンビラ|Aston Villa
ボーンマス||Bournemouth,AFC Bournemouth
ブレントフォード||Brentford
ブライトン||Brighton,Brighton and Hove Albion,Brighton & Hove Albion,Brighton Hove
バーンリー||Burnley
チェルシー||Chelsea
パレス|クリスタルパレス,Cパレス,クリスタル・パレス|Crystal Palace
エヴァートン|エバートン|Everton
フラム||Fulham
イプスウィッチ||Ipswich,Ipswich Town
リーズ||Leeds,Leeds United
レスター||Leicester,Leicester City
リヴァプール|リバプール|Liverpool
マンC|マンチェスターC,マンチェスターシティ,マンシティ|Manchester City,Man City
マンU|マンチェスターU,マンチェスターユナイテッド,マンユナイテッド|Manchester United,Man United,Man Utd
ニューカッスル|ニューカッスルU|Newcastle,Newcastle United
ノッティンガム|フォレスト,ノッティンガムF,ノッティンガム・フォレスト|Nottingham Forest,Nottingham,Nott'm Forest
サウサンプトン||Southampton
サンダーランド||Sunderland
トッテナム|スパーズ|Tottenham,Tottenham Hotspur,Spurs
ウェストハム||West Ham,West Ham United
ウルヴス|ウルブス,ウォルヴァーハンプトン,ウルヴァーハンプトン|Wolverhampton,Wolverhampton Wanderers,Wolves
ハル|ハルシティ,ハル・シティ|Hull,Hull City
コヴェントリー|コベントリー|Coventry,Coventry City
ミドルスブラ||Middlesbrough
シェフィールドU|シェフィールド・ユナイテッド|Sheffield United,Sheffield Utd
WBA|ウェストブロム|West Brom,West Bromwich Albion
ノリッジ||Norwich,Norwich City
ワトフォード||Watford
ストーク||Stoke,Stoke City
ミルウォール||Millwall
レクサム||Wrexham
バーミンガム||Birmingham,Birmingham City
QPR||QPR,Queens Park Rangers
スウォンジー||Swansea,Swansea City
ブラックバーン||Blackburn,Blackburn Rovers
プレストン||Preston,Preston North End
ブリストルC|ブリストル・シティ|Bristol City
ダービー||Derby,Derby County
ポーツマス||Portsmouth
チャールトン||Charlton,Charlton Athletic
シェフィールドW|シェフィールド・ウェンズデイ|Sheffield Wednesday
Rマドリード|レアル,レアルマドリード,レアル・マドリード,Rマドリー|Real Madrid
バルセロナ|バルサ|Barcelona,FC Barcelona,Barca
Aマドリード|アトレティコ,アトレティコマドリード,アトレティコ・マドリード,Aマドリー|Atletico Madrid,Atleti,Club Atletico de Madrid
ビルバオ|アスレティック,アスレティック・ビルバオ,Aビルバオ|Athletic Bilbao,Athletic Club,Athletic
Rソシエダ|ソシエダ,レアルソシエダ,レアル・ソシエダ|Real Sociedad
ベティス|Rベティス,レアルベティス|Real Betis,Betis
ビジャレアル|ヴィジャレアル|Villarreal
バレンシア||Valencia
セビージャ|セビリア,セヴィージャ|Sevilla
セルタ||Celta Vigo,Celta
オサスナ||Osasuna
ヘタフェ||Getafe
ジローナ||Girona
ラージョ|ラーヨ,ラージョ・バジェカーノ,ラーヨ・バジェカーノ|Rayo Vallecano,Rayo Vallecano de Madrid
マジョルカ|マヨルカ|Mallorca
アラベス|アラベス|Alaves,Deportivo Alaves
エスパニョール|エスパニョル|Espanyol,Espanyol Barcelona
エルチェ||Elche
レバンテ|レヴァンテ|Levante
オビエド|Rオビエド,レアルオビエド|Real Oviedo,Oviedo
デポルティーボ|デポル,ラコルーニャ,デポルティボ|Deportivo La Coruna,Deportivo,RC Deportivo
ラシン|ラシン・サンタンデール,サンタンデール,ラシンサンタンデール|Racing Santander,Real Racing Club,Racing Club Santander,Real Racing Club de Santander,Racing
ラスパルマス|ラス・パルマス|Las Palmas
バリャドリード|バジャドリード|Valladolid,Real Valladolid
レガネス||Leganes
アルメリア||Almeria
グラナダ||Granada
カディス||Cadiz
ヒホン|スポルティング・ヒホン|Sporting Gijon
サラゴサ||Real Zaragoza,Zaragoza
マラガ||Malaga
エイバル||Eibar
ウエスカ||Huesca
カステジョン|カステリョン|Castellon
コルドバ||Cordoba
ブルゴス||Burgos
ミランデス||Mirandes
アルバセテ||Albacete
インテル||Inter,Inter Milan,Internazionale,FC Internazionale Milano,Internazionale Milano
ミラン|ACミラン|AC Milan,Milan
ユヴェントス|ユベントス,ユーヴェ|Juventus
ナポリ||Napoli
ローマ|ASローマ|Roma,AS Roma
ラツィオ||Lazio
アタランタ||Atalanta
フィオレンティーナ||Fiorentina
ボローニャ||Bologna
トリノ||Torino
ウディネーゼ||Udinese
ジェノア||Genoa
コモ||Como
サッスオーロ||Sassuolo
レッチェ||Lecce
カリアリ||Cagliari
パルマ||Parma
モンツァ||Monza
ヴェネツィア|ベネツィア|Venezia
フロジノーネ||Frosinone
ヴェローナ|ベローナ,エラスヴェローナ|Hellas Verona,Verona
クレモネーゼ||Cremonese
ピサ||Pisa
エンポリ||Empoli
パレルモ||Palermo
サンプドリア||Sampdoria
スペツィア||Spezia
バーリ||Bari
モデナ||Modena
チェゼーナ||Cesena
カタンツァーロ||Catanzaro
サレルニターナ||Salernitana
バイエルン||Bayern Munich,Bayern,FC Bayern Munchen,Bayern Munchen
ドルトムント||Borussia Dortmund,Dortmund
レバークーゼン|レヴァークーゼン|Bayer Leverkusen,Leverkusen
ライプツィヒ|RBライプツィヒ,ライプチヒ|RB Leipzig,Leipzig
シュトゥットガルト||VfB Stuttgart,Stuttgart
フランクフルト||Eintracht Frankfurt,Frankfurt
フライブルク||SC Freiburg,Freiburg
ホッフェンハイム||TSG Hoffenheim,Hoffenheim,1899 Hoffenheim
アウクスブルク||Augsburg
ヴォルフスブルク|ボルフスブルク|VfL Wolfsburg,Wolfsburg
グラードバッハ|ボルシアMG,メンヒェングラートバッハ,グラッドバッハ|Borussia Monchengladbach,M'gladbach,Gladbach,Monchengladbach
ウニオン|ウニオン・ベルリン,ウニオンベルリン|Union Berlin
ブレーメン||Werder Bremen,Bremen
マインツ||Mainz,Mainz 05,FSV Mainz 05
ハイデンハイム||Heidenheim,1. FC Heidenheim,1. FC Heidenheim 1846
ケルン||1. FC Koln,FC Koln,Koln,Cologne
ザンクトパウリ|Zパウリ,ザンクト・パウリ|St. Pauli,St Pauli,FC St. Pauli
HSV|ハンブルガー,ハンブルク,ハンブルガーSV|Hamburger SV,Hamburg,HSV
ボーフム||VfL Bochum,Bochum
キール||Holstein Kiel,Kiel
シャルケ||Schalke 04,Schalke
ヘルタ||Hertha Berlin,Hertha BSC,Hertha
ハノーファー||Hannover 96,Hannover
パーダーボルン||SC Paderborn,Paderborn
ダルムシュタット||Darmstadt 98,Darmstadt
ニュルンベルク||Nurnberg,1. FC Nurnberg
デュッセルドルフ||Fortuna Dusseldorf
カールスルーエ||Karlsruher SC,Karlsruhe
エルフェアスベルク||SV Elversberg,Elversberg
カイザースラウテルン||Kaiserslautern,1. FC Kaiserslautern
マクデブルク||Magdeburg,1. FC Magdeburg
PSG|パリSG,パリ・サンジェルマン,パリサンジェルマン|Paris Saint Germain,Paris Saint-Germain,PSG,Paris SG
マルセイユ||Marseille,Olympique Marseille,Olympique de Marseille
リヨン||Lyon,Olympique Lyonnais
モナコ||Monaco,AS Monaco
リール||Lille
ニース||Nice
ランス|RCランス|Lens,RC Lens,Racing Club de Lens
レンヌ|スタッド・レンヌ|Rennes,Stade Rennais
ストラスブール||Strasbourg,RC Strasbourg Alsace
ナント||Nantes
ブレスト||Brest,Stade Brestois
トゥールーズ|トゥルーズ|Toulouse
オセール||Auxerre
アンジェ||Angers
ルアーヴル|ル・アーヴル,ルアーブル|Le Havre
ロリアン||Lorient
メス||Metz
パリFC||Paris FC
ルマン|ル・マン|Le Mans
トロワ||Troyes
サンテティエンヌ|サンテチエンヌ|Saint Etienne,St Etienne,AS Saint-Etienne
モンペリエ||Montpellier
スタッド・ランス|Sランス,ランス(Reims)|Reims,Stade de Reims
ギャンガン||Guingamp
レッドスター||Red Star,Red Star FC
ダンケルク||Dunkerque
アヌシー||Annecy
バスティア||Bastia
アミアン||Amiens
ラヴァル|ラバル|Laval
クレルモン||Clermont,Clermont Foot
ポー||Pau
ベンフィカ||Benfica,SL Benfica
ポルト||FC Porto,Porto
スポルティング|スポルティングCP,スポルティング・リスボン|Sporting CP,Sporting Lisbon,Sporting Clube de Portugal
ブラガ||Braga,Sporting Braga
アヤックス||Ajax,AFC Ajax
PSV|PSVアイントホーフェン|PSV Eindhoven,PSV
フェイエノールト||Feyenoord
AZ|AZアルクマール|AZ Alkmaar,AZ
トゥウェンテ||FC Twente,Twente
ユトレヒト||FC Utrecht,Utrecht
ゴーアヘッド|ゴー・アヘッド・イーグルス|Go Ahead Eagles
セルティック||Celtic
レンジャーズ||Rangers,Glasgow Rangers
ブルージュ|クラブ・ブルージュ,ブリュージュ|Club Brugge,Club Brugge KV
アンデルレヒト||Anderlecht
サンジロワーズ|ユニオンSG,ユニオン・サンジロワーズ|Union Saint-Gilloise,Union SG,Union St. Gilloise
ゲンク||Genk,KRC Genk
ヘント||Gent,KAA Gent
ガラタサライ||Galatasaray
フェネルバフチェ||Fenerbahce
ベシクタシュ||Besiktas
トラブゾンスポル||Trabzonspor
オリンピアコス||Olympiacos,Olympiakos
PAOK||PAOK,PAOK Salonika,PAOK Thessaloniki
パナシナイコス||Panathinaikos
AEK|AEKアテネ|AEK Athens
シャフタール||Shakhtar Donetsk,Shakhtar
ディナモ・キーウ|ディナモキエフ|Dynamo Kyiv,Dynamo Kiev
ザルツブルク|RBザルツブルク|Red Bull Salzburg,RB Salzburg,Salzburg
シュトゥルム|シュトゥルム・グラーツ|Sturm Graz
ヤングボーイズ||Young Boys,BSC Young Boys
バーゼル||Basel,FC Basel
スラヴィア・プラハ|スラビア・プラハ|Slavia Prague,Slavia Praha
ヴィキング|ヴァイキング|Viking FK,Viking
スロヴァン・ブラチスラヴァ|スロバン・ブラチスラバ|ŠK Slovan Bratislava,SK Slovan Bratislava,Slovan Bratislava
LASKリンツ|LASK|LASK Linz,LASK
サバフ|サバハ|Sabah FK,Sabah
スパルタ・プラハ||Sparta Prague,Sparta Praha
プルゼニ|ヴィクトリア・プルゼニ|Viktoria Plzen
コペンハーゲン||FC Copenhagen,Copenhagen,FC Kobenhavn
ミッティラン||FC Midtjylland,Midtjylland
ボデグリムト|ボデ/グリムト,ボデ・グリムト|Bodo/Glimt,Bodo Glimt
ブラン||SK Brann,Brann
マルメ||Malmo FF,Malmo
ディナモ・ザグレブ||Dinamo Zagreb
ツルヴェナ・ズヴェズダ|レッドスター・ベオグラード,ツルベナ・ズベズダ|Crvena Zvezda,Red Star Belgrade
フェレンツヴァーロシュ|フェレンツバロシュ|Ferencvaros
カラバフ||Qarabag,Qarabag FK
ルドゴレツ||Ludogorets,Ludogorets Razgrad
FCSB|ステアウア|FCSB,Steaua Bucharest
マッカビ・テルアビブ||Maccabi Tel Aviv
ツェリェ||Celje,NK Celje
カイラト||Kairat Almaty,Kairat
パフォス||Pafos FC,Pafos
"""

STOP = {
    "fc", "cf", "afc", "ac", "as", "ss", "ssc", "sc", "cd", "ud", "rc", "rcd", "sd", "us", "bc", "cfc",
    "acf", "sv", "vfb", "vfl", "tsg", "fsv", "kv", "krc", "kaa", "sk", "bsc", "nk", "ff", "ogc", "osc",
    "sco", "aj", "club", "calcio", "de", "del", "da", "the", "and", "of", "balompie", "futbol", "fk",
    "sl", "hsc", "losc", "stade", "olympique", "1", "cp", "ca", "es",
}


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("&", " and ").replace("'", "").replace("ß", "ss").replace("ø", "o")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    toks = [t for t in s.split() if t not in STOP and not t.isdigit()]
    return " ".join(toks)


class Team:
    __slots__ = ("idx", "ja", "ja_aliases", "en")

    def __init__(self, idx, ja, ja_aliases, en):
        self.idx, self.ja, self.ja_aliases, self.en = idx, ja, ja_aliases, en


TEAMS = []
_KEY = {}
for _i, _line in enumerate(l for l in _RAW.strip().splitlines() if l.strip()):
    _ja, _alias, _en = _line.split("|")
    _t = Team(_i, _ja, [a for a in _alias.split(",") if a], [e.strip() for e in _en.split(",") if e.strip()])
    TEAMS.append(_t)
    for _e in _t.en:
        _k = norm(_e)
        if _k and _k not in _KEY:
            _KEY[_k] = _t


def resolve(*names):
    """英語名（複数候補可）から Team を探す。見つからなければ None。"""
    for n in names:
        k = norm(n)
        if k in _KEY:
            return _KEY[k]
    for n in names:
        k = norm(n)
        if not k:
            continue
        close = difflib.get_close_matches(k, list(_KEY.keys()), n=1, cutoff=0.88)
        if close:
            return _KEY[close[0]]
    return None


def similarity(a: str, b: str) -> float:
    ta, tb = resolve(a), resolve(b)
    if ta and tb:
        return 1.0 if ta.idx == tb.idx else 0.0
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return 0.0
    if na == nb or na in nb or nb in na:
        return 0.95
    return difflib.SequenceMatcher(None, na, nb).ratio()


def display(*names):
    t = resolve(*names)
    if t:
        return t.ja, t.ja_aliases
    short = next((n for n in names if n), "")
    return short, []
