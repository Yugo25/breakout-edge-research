//+------------------------------------------------------------------+
//| EQBreakEA.mq5                                                    |
//| 1h EQ ブレイク手法 v1.7（候補）の EA                              |
//|                                                                  |
//| 規則：docs/algorithms/eq-break-method-v1.md（第1.7版）               |
//| もとの実装：src/breakout/eqlevel.py・exec_ltf.py、               |
//|            tools/tradingview/archive/eq_break_method_v1.pine（版 10.0）  |
//|                                                                  |
//| 1) 1h の足が確定するたびに、Equal Highs/Lows（EQ 水準）を実体で  |
//|    抜けたかを判定する（買い・売り。同じ足で両方なら買い）。       |
//| 2) 確定から30分のあいだ、1分足が確定するたびに、1分足の          |
//|    Equal Highs/Lows を探し、終値で抜けた足で成行で入る。          |
//| 3) SL は直近の押し安値の外（近すぎれば 1h の水準の外）、TP は    |
//|    直近の 1h の水準（山・過去の EQ の線）の手前。RR 1 未満は見送り。|
//| 4) 含み益 0.8R で建値へ。24時間で手仕舞い。                      |
//| どのチャートの時間足に載せても動く（判定は H1 と M1 のデータ）。 |
//| 研究の数値は Python の実装で作る。この EA は実行用。              |
//+------------------------------------------------------------------+
#property copyright "Yugo25/breakout-edge-research"
#property version   "1.70"
#property description "1h EQ Break v1.7：1h の Equal Highs/Lows の確定ブレイク → 1分足の Equal Highs/Lows の実体抜けで入る"

#include <Trade\Trade.mqh>

enum ENUM_EQ_LINE   { EQ_BOTH = 0, EQ_WICK = 1, EQ_BODY = 2 };
enum ENUM_TP_MODE   { TPM_NEAREST = 0, TPM_NEXT = 1 };
enum ENUM_SL_ORIGIN { SLO_STRUCTURE = 0, SLO_FIRST = 1 };
enum ENUM_SERVER_TZ { TZ_NY_PLUS_7 = 0, TZ_FIXED_GMT = 1, TZ_AUTO = 2 };

input group "1h：EQ 水準とブレイク"
input ENUM_EQ_LINE InpLine   = EQ_BOTH; // 山に使う値（BOTH＝高値と実体の端）
input int          InpK      = 5;       // 山の左右の本数
input int          InpN      = 160;     // さかのぼる本数
input double       InpTol    = 0.15;    // そろう幅 ×ATR
input int          InpSep    = 2;       // 最初と最後のタッチの最小間隔（本）
input int          InpRecent = 50;      // 最後のタッチからブレイクまでの最大の本数
input double       InpDep    = 0.2;     // 離れた足：終値の深さ ×ATR
input int          InpClN    = 3;       // 訪問が1回のとき：タッチの足の最小の数
input int          InpClS    = 4;       // 訪問が1回のとき：最初と最後のタッチの最小間隔（本）
input bool         InpCross  = true;    // 上から割ってきた動きの中の足を、訪問に数えない（第1.6版）

input group "1分足：エントリー"
input int          InpWin    = 30;      // きっかけを待つ時間（分）
input int          InpLook   = 90;      // 構造を探す範囲（確定の何分前から）
input int          InpForm   = 30;      // 構造の水準：終値で抜かれてから経っているべき時間（分）
input int          InpSepM   = 3;       // 最初と最後のタッチの最小間隔（分）。第1.6版で 2→3（本人の決定）
input double       InpEqTol  = 0.10;    // 帯の幅 ×ATR(1h)
input double       InpEqDep  = 0.15;    // 構造の中の押しの最小の深さ ×ATR(1h)
input bool         InpGap    = true;    // 1h のブレイク足が窓を開けて水準を越えていたら見送る
input double       InpRt     = 0.15;    // 再テスト：1h の水準の帯 ×ATR（0 で使わない）

input group "SL・TP・管理"
input double         InpSpread = 0.0;           // 規則に使うスプレッド（価格。0 なら判定時の実際のスプレッド）
input ENUM_SL_ORIGIN InpSlOrg  = SLO_STRUCTURE; // SL の起点（STRUCTURE＝直近の押し安値、FIRST＝構造の1つ目のタッチ）
input double         InpBuf    = 1.0;           // SL・TP の余白（スプレッドの何倍）
input double         InpRminC  = 4.0;           // SL の最小の幅（スプレッドの何倍）
input double         InpRminA  = 0.0;           // SL の最小の幅 ×ATR
input double         InpRRmin  = 1.0;           // RR の下限
input ENUM_TP_MODE   InpTpMode = TPM_NEAREST;   // TP（NEAREST＝直近の水準だけ、NEXT＝RR が足りる水準まで先へ）
input bool           InpTpEq   = true;          // TP の候補に、過去の 1h の EQ の線を加える
input double         InpRRdef  = 2.0;           // 先に水準がない・遠すぎるときの TP ×R
input double         InpRRfar  = 3.5;           // 直近の水準までの RR がこれを超えたら「遠すぎる」
input bool           InpTpNear = true;          // 抜けた1分足の構造と同じ高さの 1h の山を、TP の上限にしない（第1.7版）
input int            InpLvK    = 3;             // TP 用の 1h 水準：山の左右の本数
input int            InpLvN    = 360;           // TP 用の 1h 水準：さかのぼる本数
input double         InpBE     = 0.8;           // 建値に移す含み益 ×R（0 で使わない）
input int            InpHold   = 24;            // 最長の保有（時間）

input group "時間帯"
input ENUM_SERVER_TZ InpTz     = TZ_NY_PLUS_7;  // サーバー時刻（NY_PLUS_7＝NY時間+7。夏冬で GMT+2/+3 の業者の多く）
input int            InpGmtOff = 2;             // FIXED_GMT のとき：サーバー時刻の GMT からのずれ（時間）
input bool           InpBlk    = true;          // NY の見送り時間帯を使う
input int            InpBlk0   = 12;            // 見送り：開始（NY の時）
input int            InpBlk1   = 17;            // 見送り：終了（NY の時、含まない）

input group "発注"
input bool   InpTrade      = true;      // 発注する（false ならシグナルと記録だけ）
input double InpRiskPct    = 0.5;       // 1回の損失（残高の %）
input double InpFixLot     = 0.0;       // 固定ロット（0 より大きければ、こちらを使う）
input double InpMaxLot     = 10.0;      // ロットの上限
input bool   InpOnePos     = false;     // 取引中は次の確定ブレイクを受けない（false＝研究と同じく事象ごとに取る。ネッティング口座では自動で true）
input bool   InpAllowLong  = true;      // 買いを取る
input bool   InpAllowShort = true;      // 売りを取る
input int    InpSlip       = 20;        // 許容スリッページ（ポイント）
input long   InpMagic      = 20261117;  // マジックナンバー
input bool   InpDraw       = true;      // チャートに線と印を描く
input bool   InpAlert      = false;     // 入ったときに Alert を出す
input bool   InpLog        = true;      // 記録を CSV に書く（共通フォルダ Common\\Files\\EQB_<銘柄>.csv。研究との突き合わせ用）

//--- 見送りの理由（集計の添字）
#define SK_TIME    0   // 時間帯
#define SK_GAP     1   // 窓
#define SK_NEG     2   // 否定
#define SK_NOSTR   3   // 構造なし
#define SK_TIMEOUT 4   // タイムアウト
#define SK_SLNEAR  5   // SL近すぎ
#define SK_RR      6   // RR不足
#define SK_BUSY    7   // 取引中
#define SK_ORDER   8   // 発注できない（ストップレベル・ロット・遅れ・発注失敗）
#define SK_DIR     9   // その向きを取らない設定
#define SK_COUNT   10

string SK_NAME[SK_COUNT] = {"時間帯", "窓", "否定", "構造なし", "タイムアウト", "SL近すぎ", "RR不足", "取引中", "発注できない", "向きの設定"};
//--- 記録（CSV）に書く英字の記号（1.63。1.62 は日本語を ANSI で書いて「?」になっていた）
string SK_CODE[SK_COUNT] = {"time", "gap", "negated", "nostructure", "timeout", "slnear", "rr", "busy", "order", "dir"};

CTrade   trade;
datetime g_lastH1     = 0;   // 最後に処理した 1h の足（ブレイク足）の始まり
datetime g_lastM1Open = 0;   // 最後に見た 1分足の始まり（新しい足の検出）
int      g_hourNo     = 0;   // 処理した 1h の足の通し番号
long     g_tzOffset   = 0;   // TZ_AUTO のときの、サーバー時刻 − GMT（秒）

//--- 待っている事象（1h の確定ブレイク）
int      g_dir = 0;          // +1 買い・−1 売り・0 待っていない
double   g_L = 0, g_A = 0, g_neg = 0;
datetime g_tb = 0, g_t0 = 0, g_lastStep = 0;
bool     g_seen = false;     // 30分のあいだに 1分足の構造が一度でも見えたか
double   g_sLv[];            // TP の候補：1h の山（実際の価格）
double   g_sLvE[];           // TP の候補：過去の EQ の線（実際の価格）

//--- 過去の EQ の線（TP の候補にする）
double g_eqL[];
int    g_eqI[];
bool   g_eqUp[];
bool   g_eqDn[];

//--- 記録（CSV）
int    g_log = INVALID_HANDLE;

//--- 集計
int    g_nEvent = 0, g_nTrade = 0;
int    g_skip[SK_COUNT];
string g_lastMsg = "";

//+------------------------------------------------------------------+
//| 小さな道具                                                        |
//+------------------------------------------------------------------+
void PushD(double &a[], double v) { int n = ArraySize(a); ArrayResize(a, n + 1); a[n] = v; }

string Px(double v) { return DoubleToString(v, _Digits); }

string DirName(int d) { return d == 1 ? "買い" : "売り"; }

//--- 米国の夏時間（3月の第2日曜 2:00 〜 11月の第1日曜 2:00、NY の時計）
datetime NthSunday(int year, int mon, int nth)
{
   MqlDateTime s;
   ZeroMemory(s);
   s.year = year; s.mon = mon; s.day = 1;
   datetime d = StructToTime(s);
   MqlDateTime s2;
   TimeToStruct(d, s2);
   int first = 1 + (7 - s2.day_of_week) % 7;
   return d + (datetime)((first - 1 + 7 * (nth - 1)) * 86400);
}

bool UsDst(datetime utc)
{
   MqlDateTime s;
   TimeToStruct(utc, s);
   datetime st = NthSunday(s.year, 3, 2) + 7 * 3600;    // 2:00 EST ＝ 7:00 UTC
   datetime en = NthSunday(s.year, 11, 1) + 6 * 3600;   // 2:00 EDT ＝ 6:00 UTC
   return utc >= st && utc < en;
}

//--- サーバー時刻 → NY の時
int NyHour(datetime server)
{
   MqlDateTime s;
   if(InpTz == TZ_NY_PLUS_7)
   {
      TimeToStruct((datetime)((long)server - 7 * 3600), s);
      return s.hour;
   }
   long off = (InpTz == TZ_FIXED_GMT) ? (long)InpGmtOff * 3600 : g_tzOffset;
   datetime utc = (datetime)((long)server - off);
   datetime ny = (datetime)((long)utc - (UsDst(utc) ? 4 : 5) * 3600);
   TimeToStruct(ny, s);
   return s.hour;
}

//--- サーバー時刻 → UTC（研究の記録は UTC）
datetime ServerToUtc(datetime server)
{
   if(InpTz == TZ_NY_PLUS_7)
   {
      datetime ny = (datetime)((long)server - 7 * 3600);
      datetime guess = (datetime)((long)ny + 5 * 3600);           // 冬時間とみなした UTC で夏時間かを判定する
      return (datetime)((long)ny + (UsDst(guess) ? 4 : 5) * 3600);
   }
   long off = (InpTz == TZ_FIXED_GMT) ? (long)InpGmtOff * 3600 : g_tzOffset;
   return (datetime)((long)server - off);
}

string Utc(datetime server) { return TimeToString(ServerToUtc(server), TIME_DATE | TIME_MINUTES); }

//--- 記録の1行。kind：event（1h の確定ブレイク）・skip（見送り）・entry（入った）・be（建値へ）・exit（決済）・expire（期限）
void Log(string kind, datetime t0, int d, double L, string reason, double entry = 0, double sl = 0, double tp = 0,
         double R = 0, double rr = 0, double lots = 0, double profit = 0, long pos = 0, string extra = "")
{
   if(g_log == INVALID_HANDLE) return;
   FileWrite(g_log, kind, Utc(TimeCurrent()), t0 > 0 ? Utc(t0) : "", d == 1 ? "long" : (d == -1 ? "short" : ""),
             L != 0 ? Px(L) : "", reason, entry != 0 ? Px(entry) : "", sl != 0 ? Px(sl) : "", tp != 0 ? Px(tp) : "",
             R != 0 ? Px(R) : "", rr != 0 ? DoubleToString(rr, 3) : "", lots != 0 ? DoubleToString(lots, 2) : "",
             profit != 0 ? DoubleToString(profit, 2) : "", pos != 0 ? IntegerToString(pos) : "",
             DoubleToString(SymbolInfoDouble(_Symbol, SYMBOL_ASK) - SymbolInfoDouble(_Symbol, SYMBOL_BID), _Digits), extra);
}

double RuleSpread()
{
   if(InpSpread > 0) return InpSpread;
   double sp = SymbolInfoDouble(_Symbol, SYMBOL_ASK) - SymbolInfoDouble(_Symbol, SYMBOL_BID);
   if(sp <= 0) sp = (double)SymbolInfoInteger(_Symbol, SYMBOL_SPREAD) * _Point;
   return sp;
}

bool HasPosition()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(tk == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) == _Symbol && PositionGetInteger(POSITION_MAGIC) == InpMagic) return true;
   }
   return false;
}

//--- 取引中は次を受けないか（ネッティング口座では、同じ銘柄の2つ目の注文が1つ目と相殺されるので必ず受けない）
bool OnePosOnly()
{
   return InpOnePos || AccountInfoInteger(ACCOUNT_MARGIN_MODE) != ACCOUNT_MARGIN_MODE_RETAIL_HEDGING;
}

//--- 描画
void DrawLine(string name, datetime t1, double p1, datetime t2, double p2, color c, int width, ENUM_LINE_STYLE st)
{
   if(!InpDraw) return;
   name = "EQB_" + name;
   if(ObjectFind(0, name) < 0) ObjectCreate(0, name, OBJ_TREND, 0, t1, p1, t2, p2);
   ObjectSetInteger(0, name, OBJPROP_TIME, 0, t1);
   ObjectSetDouble(0, name, OBJPROP_PRICE, 0, p1);
   ObjectSetInteger(0, name, OBJPROP_TIME, 1, t2);
   ObjectSetDouble(0, name, OBJPROP_PRICE, 1, p2);
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, width);
   ObjectSetInteger(0, name, OBJPROP_STYLE, st);
   ObjectSetInteger(0, name, OBJPROP_RAY_RIGHT, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
}

void DrawText(string name, datetime t, double p, string txt, color c)
{
   if(!InpDraw) return;
   name = "EQB_" + name;
   if(ObjectFind(0, name) < 0) ObjectCreate(0, name, OBJ_TEXT, 0, t, p);
   ObjectSetInteger(0, name, OBJPROP_TIME, 0, t);
   ObjectSetDouble(0, name, OBJPROP_PRICE, 0, p);
   ObjectSetString(0, name, OBJPROP_TEXT, txt);
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 8);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
}

void Note(string msg)
{
   g_lastMsg = TimeToString(TimeCurrent(), TIME_DATE | TIME_MINUTES) + "  " + msg;
   Print("[EQB] ", msg);
}

void Skip(int code, datetime t, double px, string extra = "")
{
   g_skip[code]++;
   string msg = DirName(g_dir) + " 見送り：" + SK_NAME[code] + extra + "（1h の確定 " + TimeToString(g_t0, TIME_DATE | TIME_MINUTES) + "・水準 " + Px(g_L) + "）";
   Note(msg);
   Log("skip", g_t0, g_dir, g_L, SK_CODE[code], 0, 0, 0, 0, 0, 0, 0, 0, code == SK_RR ? extra : "");
   DrawText("skip_" + IntegerToString((long)g_t0), t, px, "見送り：" + SK_NAME[code] + extra, clrGray);
   g_dir = 0;
}

//+------------------------------------------------------------------+
//| 1h：ATR(14)（ブレイク足の1本前まで）                              |
//| r は時系列（r[0]＝ブレイク足）                                    |
//+------------------------------------------------------------------+
double AtrPrev(const MqlRates &r[])
{
   double s = 0;
   for(int i = 1; i <= 14; i++)
   {
      double pc = r[i + 1].close;
      double tr = MathMax(r[i].high - r[i].low, MathMax(MathAbs(r[i].high - pc), MathAbs(r[i].low - pc)));
      s += tr;
   }
   return s / 14.0;
}

//--- 向きをそろえた配列（買いの形）。売りは上下を反転する。添字 0＝ブレイク足
void Orient(const MqlRates &r[], int d, double &hi[], double &bt[], double &op[], double &cl[])
{
   int n = ArraySize(r);
   ArrayResize(hi, n); ArrayResize(bt, n); ArrayResize(op, n); ArrayResize(cl, n);
   for(int i = 0; i < n; i++)
   {
      if(d == 1)
      {
         hi[i] = r[i].high; bt[i] = MathMax(r[i].open, r[i].close); op[i] = r[i].open; cl[i] = r[i].close;
      }
      else
      {
         hi[i] = -r[i].low; bt[i] = -MathMin(r[i].open, r[i].close); op[i] = -r[i].open; cl[i] = -r[i].close;
      }
   }
}

//+------------------------------------------------------------------+
//| 1h の EQ 水準の確定ブレイク（規則書 §3。Pine の f_eq と同じ）      |
//| 買いの形で書く。添字 i＝ブレイク足から i 本前                      |
//| 返り値：見つかれば true。L・訪問の数・最初と最後のタッチ（何本前）・窓 |
//+------------------------------------------------------------------+
bool DetectEQ(const double &hi[], const double &bt[], const double &op[], const double &cl[], double a,
              double &outL, int &outN, int &outFirst, int &outLast, bool &outGap)
{
   outN = 0; outL = 0; outFirst = 0; outLast = 0; outGap = false;
   if(a <= 0 || cl[0] <= cl[1]) return false;
   double tol = InpTol * a, dep = InpDep * a;
   double loV = cl[1] - tol, hiV = cl[0] - tol;
   if(hiV <= loV) return false;
   //--- E1 水準の候補：山（左右 K 本。右の K 本はブレイク足より前）の値のうち、帯を上に抜けた値
   double cand[];
   for(int i = InpK + 1; i <= InpN; i++)
   {
      bool pw = true, pb = true;
      for(int j = 1; j <= InpK; j++)
      {
         if(hi[i] < hi[i + j] || hi[i] < hi[i - j]) pw = false;
         if(bt[i] < bt[i + j] || bt[i] < bt[i - j]) pb = false;
      }
      if(pw && InpLine != EQ_BODY && hi[i] >= loV && hi[i] < hiV) PushD(cand, hi[i]);
      if(pb && InpLine != EQ_WICK && bt[i] >= loV && bt[i] < hiV) PushD(cand, bt[i]);
   }
   int m = ArraySize(cand);
   if(m == 0) return false;
   ArraySort(cand);
   double bestL = 0;
   int bestN = 0, bestFirst = 0, bestLast = 0;
   for(int c = 0; c < m; c++)
   {
      double L = cand[c];
      //--- E2 形成の始まり：終値が帯の上にあった最後の足の次から
      int S0 = InpN;
      for(int i = 1; i <= InpN; i++)
         if(cl[i] > L + tol) { S0 = i - 1; break; }
      if(S0 < 1) continue;
      double zone = L - tol, top = L + tol, thr = L - dep;
      bool armed = false, clr = true, prevT = false, cR = false;
      bool cross = InpCross && op[S0] > top;   // 形成の最初の足が帯の上（ブレイク側）から来た（第1.6版）
      int cF = 0, cL = 0, cN = 0, nV = 0, firstOff = 0, lastOff = 0, v1N = 0;
      for(int i = S0; i >= 1; i--)
      {
         if(cross && hi[i] < zone) cross = false;                 // (a) 帯から一度離れた
         else if(cross && i < S0 && hi[i] >= zone && hi[i] >= hi[i + 1] && cl[i + 1] <= thr)
         { cross = false; armed = true; }                         // (b) 下で終えた足のあと、高値を切り上げて帯へ戻ってきた
         bool away  = cl[i] <= thr && !cross;
         bool touch = (hi[i] >= zone && hi[i] <= top) || (bt[i] >= zone && bt[i] <= top);
         //--- 反応の足（第1.4版）：1本前の足も帯に触れていて、それより高値が低い足は除く
         bool react = touch && !(prevT && hi[i] < hi[i + 1]);
         if(cF != 0)
         {
            if(touch) { cL = i; cN++; cR = cR || react; }
            if(away)
            {
               if(cR)   // 反応の足が1本もない訪問は数えない
               {
                  nV++;
                  if(firstOff == 0) firstOff = cF;
                  lastOff = cL;
                  if(nV == 1) v1N = cN;
               }
               cF = 0;
               armed = true;
            }
         }
         else if(armed && touch)
         {
            if(clr || nV == 0) { cF = i; cL = i; cN = 1; cR = react; }
            else
            {
               lastOff = i;
               if(nV == 1) v1N++;
            }
         }
         else if(away)
            armed = true;
         if(touch) clr = false;
         else if(hi[i] < zone) clr = true;
         prevT = touch;
      }
      //--- E6・E7
      bool okV = nV >= 2 || (nV == 1 && v1N >= InpClN && firstOff - lastOff >= InpClS);
      if(okV && firstOff - lastOff >= InpSep && lastOff <= InpRecent)
      {
         if(bestN == 0 || (nV >= 2 && bestN < 2))
         {
            bestL = L; bestN = nV; bestFirst = firstOff; bestLast = lastOff;
         }
         if(bestN >= 2) break;
      }
   }
   if(bestN == 0) return false;
   outL = bestL; outN = bestN; outFirst = bestFirst; outLast = bestLast;
   outGap = op[0] > bestL + tol;   // E9 窓
   return true;
}

//+------------------------------------------------------------------+
//| TP 用の 1h の水準（山）。その後の終値で越えられていないもの。     |
//| 買いの形の値を、近い順（昇順）に。同じ値は1つにまとめる           |
//+------------------------------------------------------------------+
void Levels(const double &hi[], const double &bt[], const double &cl[], double &lv[])
{
   ArrayResize(lv, 0);
   double tmp[];
   double runC = cl[0];
   for(int i = 1; i <= InpLvN; i++)
   {
      if(i > InpLvK)
      {
         bool p1 = true, p2 = true;
         for(int j = 1; j <= InpLvK; j++)
         {
            if(hi[i] < hi[i + j] || hi[i] < hi[i - j]) p1 = false;
            if(bt[i] < bt[i + j] || bt[i] < bt[i - j]) p2 = false;
         }
         if(p1 && hi[i] >= runC && hi[i] > cl[0]) PushD(tmp, hi[i]);
         if(p2 && bt[i] >= runC && bt[i] > cl[0]) PushD(tmp, bt[i]);
      }
      runC = MathMax(runC, cl[i]);
   }
   ArraySort(tmp);
   for(int i = 0; i < ArraySize(tmp); i++)               // 同じ値は1つにまとめ、すべて残す（1.61。1.60 までは重なったまま6つで、入値より上の山を取りこぼすことがあった）
      if(i == 0 || tmp[i] != tmp[i - 1]) PushD(lv, tmp[i]);
}

//+------------------------------------------------------------------+
//| 1h の足（shift 本前）の確定を処理する                            |
//| live＝false は、起動時に過去をたどって EQ の線の記録だけを作る    |
//+------------------------------------------------------------------+
void ProcessHour(int shift, bool live)
{
   int cnt = MathMax(InpN + InpK, InpLvN + InpLvK) + 20;
   MqlRates r[];
   ArraySetAsSeries(r, true);
   if(CopyRates(_Symbol, PERIOD_H1, shift, cnt, r) != cnt) return;
   datetime tb = r[0].time, t0 = tb + 3600;
   double pCl = r[0].close;
   g_hourNo++;
   //--- 過去の EQ の線：この足の終値が越えていたら、その向きの TP の候補から外す。古いものは捨てる
   for(int i = ArraySize(g_eqL) - 1; i >= 0; i--)
   {
      if(g_hourNo - g_eqI[i] > InpLvN)
      {
         ArrayRemove(g_eqL, i, 1); ArrayRemove(g_eqI, i, 1); ArrayRemove(g_eqUp, i, 1); ArrayRemove(g_eqDn, i, 1);
      }
      else
      {
         if(pCl > g_eqL[i]) g_eqUp[i] = false;
         if(pCl < g_eqL[i]) g_eqDn[i] = false;
      }
   }
   double A = AtrPrev(r);
   double hiU[], btU[], opU[], clU[], hiD[], btD[], opD[], clD[];
   Orient(r, 1, hiU, btU, opU, clU);
   Orient(r, -1, hiD, btD, opD, clD);
   double LL, LS;
   int nL, nS, fL, fS, zL, zS;
   bool gL, gS;
   bool okL = DetectEQ(hiU, btU, opU, clU, A, LL, nL, fL, zL, gL);
   bool okS = DetectEQ(hiD, btD, opD, clD, A, LS, nS, fS, zS, gS);
   int d = okL ? 1 : (okS ? -1 : 0);
   if(d == 0) return;
   double L      = d == 1 ? LL : -LS;
   int    nVis   = d == 1 ? nL : nS;
   int    fOff   = d == 1 ? fL : fS;
   bool   gapEv  = d == 1 ? gL : gS;
   color  col    = d == 1 ? clrTeal : clrCrimson;
   string key    = IntegerToString((long)tb);
   DrawLine("eq_" + key, r[fOff].time, L, t0, L, col, 2, STYLE_SOLID);
   if(live)
   {
      g_nEvent++;
      int hr = NyHour(t0);
      bool blocked = InpBlk && (InpBlk0 <= InpBlk1 ? (hr >= InpBlk0 && hr < InpBlk1) : (hr >= InpBlk0 || hr < InpBlk1));
      bool gap = InpGap && gapEv;
      string info = (d == 1 ? "1h EQH ブレイク" : "1h EQL ブレイク") + "・訪問 " + IntegerToString(nVis) + "・" + TimeToString(r[fOff].time, TIME_DATE | TIME_MINUTES) + " から";
      DrawText("ev_" + key, t0, d == 1 ? r[0].low : r[0].high, info, col);
      Note(DirName(d) + " " + info + "・水準 " + Px(L) + "・NY " + IntegerToString(hr) + "時");
      Log("event", t0, d, L, "", 0, 0, 0, A, 0, 0, 0, 0, "visits=" + IntegerToString(nVis) + ";first=" + Utc(r[fOff].time));
      //--- 待つ状態にする（見送りの判定は Skip が g_dir を使うので、先に入れる）
      g_dir = d; g_L = L; g_A = A; g_neg = d == 1 ? r[0].low : r[0].high;
      g_tb = tb; g_t0 = t0; g_seen = false; g_lastStep = t0 - 60;
      if(blocked)                                      Skip(SK_TIME, t0, d == 1 ? r[0].high : r[0].low);
      else if(gap)                                     Skip(SK_GAP, t0, d == 1 ? r[0].high : r[0].low);
      else if(OnePosOnly() && HasPosition())           Skip(SK_BUSY, t0, d == 1 ? r[0].high : r[0].low);
      else if((d == 1 && !InpAllowLong) || (d == -1 && !InpAllowShort)) Skip(SK_DIR, t0, d == 1 ? r[0].high : r[0].low);
      else
      {
         //--- TP の候補の写し（この確定の時点のもの）
         double lv[];
         if(d == 1) Levels(hiU, btU, clU, lv);
         else       Levels(hiD, btD, clD, lv);
         ArrayResize(g_sLv, 0);
         for(int i = 0; i < ArraySize(lv); i++) PushD(g_sLv, d * lv[i]);
         ArrayResize(g_sLvE, 0);
         for(int i = 0; i < ArraySize(g_eqL); i++)
            if(d == 1 ? g_eqUp[i] : g_eqDn[i]) PushD(g_sLvE, g_eqL[i]);
      }
   }
   //--- この線を、過去の EQ の線に加える
   int k = ArraySize(g_eqL);
   ArrayResize(g_eqL, k + 1); ArrayResize(g_eqI, k + 1); ArrayResize(g_eqUp, k + 1); ArrayResize(g_eqDn, k + 1);
   g_eqL[k] = L; g_eqI[k] = g_hourNo; g_eqUp[k] = true; g_eqDn[k] = true;
}

//+------------------------------------------------------------------+
//| 発注                                                              |
//+------------------------------------------------------------------+
double LotsFor(int d, double entry, double sl)
{
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   double vmin = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double vmax = MathMin(SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX), InpMaxLot);
   double lots;
   if(InpFixLot > 0)
      lots = InpFixLot;
   else
   {
      double loss = 0;
      if(!OrderCalcProfit(d == 1 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL, _Symbol, 1.0, entry, sl, loss) || loss >= 0)
      {
         double tv = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
         double ts = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
         if(tv <= 0 || ts <= 0) return 0;
         loss = -MathAbs(entry - sl) / ts * tv;
      }
      double money = AccountInfoDouble(ACCOUNT_BALANCE) * InpRiskPct / 100.0;
      lots = money / (-loss);
   }
   if(step > 0) lots = MathFloor(lots / step) * step;
   if(lots < vmin) return 0;
   return MathMin(lots, vmax);
}

double NormPx(double p)
{
   double ts = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   if(ts > 0) p = MathRound(p / ts) * ts;
   return NormalizeDouble(p, _Digits);
}

void OpenTrade(int d, datetime t, double entry, double sl, double tp, double R, double rr, string slType, bool tpEq,
               double lvlReal, datetime lvlFrom)
{
   string info = DirName(d) + " " + Px(entry) + "・SL " + Px(sl) + "（" + slType + "）・TP " + Px(tp) + (tpEq ? "（EQ の線）" : "")
                 + "・RR " + DoubleToString(rr, 2) + "・確定から " + IntegerToString((int)((t + 60 - g_t0) / 60)) + "分";
   color col = d == 1 ? clrTeal : clrCrimson;
   string key = IntegerToString((long)g_t0);
   DrawLine("ltf_" + key, lvlFrom, lvlReal, t, lvlReal, clrDodgerBlue, 2, STYLE_SOLID);
   DrawLine("sl_" + key, t, sl, t + 3600, sl, clrRed, 1, STYLE_DOT);
   DrawLine("tp_" + key, t, tp, t + 3600, tp, clrGreen, 1, STYLE_DOT);
   DrawText("in_" + key, t, sl, info, col);
   if(InpAlert) Alert("EQB ", _Symbol, " ", info);
   if(!InpTrade) { g_nTrade++; Note("シグナル（発注しない設定）：" + info); Log("entry", g_t0, d, g_L, "signal", entry, sl, tp, R, rr); return; }
   //--- ストップレベル
   double pt = _Point;
   long lvlPts = SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double minDist = (double)lvlPts * pt;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID), ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   sl = NormPx(sl); tp = NormPx(tp);
   bool okStops = d == 1 ? (bid - sl >= minDist && tp - ask >= minDist) : (sl - ask >= minDist && bid - tp >= minDist);
   if(!okStops) { Skip(SK_ORDER, t, sl, "（SL・TP がストップレベルより近い）"); return; }
   double lots = LotsFor(d, entry, sl);
   if(lots <= 0) { Skip(SK_ORDER, t, sl, "（ロットが最小に届かない）"); return; }
   bool ok = d == 1 ? trade.Buy(lots, _Symbol, 0.0, sl, tp, "EQB v1.7") : trade.Sell(lots, _Symbol, 0.0, sl, tp, "EQB v1.7");
   if(!ok || (trade.ResultRetcode() != TRADE_RETCODE_DONE && trade.ResultRetcode() != TRADE_RETCODE_PLACED))
   {
      Skip(SK_ORDER, t, sl, "（発注失敗 " + IntegerToString((int)trade.ResultRetcode()) + "）");
      return;
   }
   g_nTrade++;
   GlobalVariableSet("EQB_R_" + IntegerToString((long)trade.ResultOrder()), R);
   Note("入った：" + info + "・" + DoubleToString(lots, 2) + " lot");
   Log("entry", g_t0, d, g_L, (slType == "起点" ? "origin" : "outside") + (tpEq ? ";tp=eq" : ""), trade.ResultPrice() > 0 ? trade.ResultPrice() : entry, sl, tp, R, rr, lots, 0, (long)trade.ResultOrder(), "signal_entry=" + Px(entry));
}

//+------------------------------------------------------------------+
//| 1分足を1本進める（規則書 §5〜§7。Pine の f_step と同じ）          |
//| r は古い順。r[jj]＝いま確定した1分足。live＝最新の足か            |
//+------------------------------------------------------------------+
void Step(const MqlRates &r[], int jj, bool live)
{
   int d = g_dir;
   datetime t = r[jj].time;
   double h = r[jj].high, l = r[jj].low, c = r[jj].close;
   double spread = RuleSpread();
   double buf = InpBuf * spread;
   double rmin = MathMax(InpRminC * spread, InpRminA * g_A);
   //--- X3・X4：30分を過ぎた
   if(t >= g_t0 + InpWin * 60) { Skip(g_seen ? SK_TIMEOUT : SK_NOSTR, t, d == 1 ? h : l); return; }
   //--- X2：ブレイク足の安値（売りは高値）を割った
   if((d == 1 && l < g_neg) || (d == -1 && h > g_neg)) { Skip(SK_NEG, t, d == 1 ? h : l); return; }
   double Lv = d * g_L;
   datetime tLo = g_t0 - InpLook * 60;
   int i0 = jj;
   while(i0 > 0 && r[i0 - 1].time >= tLo) i0--;
   int n = jj - i0;
   //--- T6 再テスト：確定のあと（いまの足より前）に 1h の水準の帯へ戻った最後の足
   int rtIdx = -1;
   if(InpRt > 0)
      for(int q = jj - 1; q >= 0 && r[q].time >= g_t0; q--)
      {
         bool hit = d == 1 ? r[q].low <= g_L + InpRt * g_A : r[q].high >= g_L - InpRt * g_A;
         if(hit) { rtIdx = q; break; }
      }
   //--- T1〜T4：1分足の Equal Highs（買いの形）
   double lvl = 0;
   bool found = false;
   int b1 = -1, org = -1;
   double bw = MathMax(spread, InpEqTol * g_A), depth = InpEqDep * g_A;
   int sep = MathMax(1, InpSepM), form = MathMax(1, InpForm);
   if(n >= 3)
   {
      double wH[], wL[], wC[], wB[];
      ArrayResize(wH, n); ArrayResize(wL, n); ArrayResize(wC, n); ArrayResize(wB, n);
      for(int i = 0; i < n; i++)
      {
         int q = i0 + i;
         wH[i] = d == 1 ? r[q].high : -r[q].low;
         wL[i] = d == 1 ? r[q].low : -r[q].high;
         wC[i] = d * r[q].close;
         wB[i] = d == 1 ? MathMax(r[q].open, r[q].close) : -MathMin(r[q].open, r[q].close);
      }
      double ref = MathMax(Lv, wC[n - 1]);
      double sH[];
      ArrayCopy(sH, wH);
      ArraySort(sH);                              // 昇順。高いほう（末尾）から試す
      for(int p = n - 1; p >= 0; p--)
      {
         double L = sH[p];
         if(L < ref) break;
         if(p < n - 1 && L == sH[p + 1]) continue;              // 同じ値は1回だけ
         if(p == 0 || sH[p - 1] < L - bw / 2) continue;         // その高さに高値が2つそろっていない
         int start = 0;
         for(int i = n - 1; i >= 0; i--)
            if(wC[i] > L + depth) { start = i + 1; break; }
         if(start > 0 && n - start < form) continue;            // 終値で抜かれてから間もない（途中の棚）
         if(start > n - 1) continue;
         double zone = L - bw;
         int tF = -1, tL = -1, nT = 0, eF = -1, eL = -1, nE = 0, og = -1, lastT = -1;
         bool clr = false;
         double mn = 0, mnAt = 0;
         for(int i = start; i < n; i++)
         {
            double hh = wH[i], bb = wB[i];
            bool touch = (hh >= zone && hh <= L) || (bb >= zone && bb <= L);
            if(tF >= 0) mn = MathMin(mn, wL[i]);
            if(touch)
            {
               if(tF < 0) { tF = i; mn = wL[i]; }
               if(clr && lastT >= 0) og = lastT;
               clr = false;
               lastT = i; tL = i; nT++;
               mnAt = mn;
               if(hh >= L - bw / 2 && hh <= L) { if(eF < 0) eF = i; eL = i; nE++; }
            }
            else if(hh < zone && tF >= 0)
               clr = true;
         }
         bool fresh = rtIdx < 0 || (eL >= 0 && i0 + eL >= rtIdx);   // T6：再テストのあとにも、その高さの高値がある
         if(nT >= 2 && tL - tF >= sep && mnAt <= L - depth && nE >= 2 && eL - eF >= sep && fresh)
         {
            lvl = L; b1 = i0 + tF; org = i0 + (og >= 0 ? og : tF); found = true;
            break;
         }
      }
   }
   if(!found) return;
   g_seen = true;
   if(d * c <= lvl) return;                          // T5：まだ終値で抜けていない
   if(!live) { Skip(SK_ORDER, t, d == 1 ? h : l, "（きっかけの足を遅れて処理した）"); return; }
   //--- 入る（いまの価格で）
   double entryReal = d == 1 ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double entry = d * entryReal;
   //--- §6 SL：直近の押し安値の外（起点）
   int p0 = (InpSlOrg == SLO_FIRST ? b1 : org) + 1;
   double s1 = d == 1 ? l : -h;
   for(int q = p0; q < jj; q++) s1 = MathMin(s1, d == 1 ? r[q].low : -r[q].high);
   double sl = s1 - buf;
   string slType = "起点";
   if(entry - sl < rmin)
   {
      //--- 近すぎれば、水準の外（ブレイク足の高値を付けた1分足からの安値と、1h の水準の低いほう）
      int pk = -1;
      double best = -DBL_MAX;
      for(int q = 0; q < jj; q++)
      {
         if(r[q].time < g_tb || r[q].time >= g_t0) continue;
         double v = d == 1 ? r[q].high : -r[q].low;
         if(v > best) { best = v; pk = q; }
      }
      double s2 = d == 1 ? l : -h;
      if(pk >= 0)
         for(int q = pk; q < jj; q++) s2 = MathMin(s2, d == 1 ? r[q].low : -r[q].high);
      sl = MathMin(Lv, s2) - buf;
      slType = "水準の外";
      if(entry - sl < rmin) { Skip(SK_SLNEAR, t, d == 1 ? h : l); return; }
   }
   double R = entry - sl;
   //--- §7 TP：1h の山と、RR が下限以上になる EQ の線のうち、いちばん近いものの手前
   double up[];
   double eqNear = DBL_MAX;
   for(int i = 0; i < ArraySize(g_sLv); i++)
   {
      double v = d * g_sLv[i];
      if(v > entry && !(InpTpNear && v <= lvl + bw)) PushD(up, v);   // 抜けた1分足の構造と同じ高さの山は、いま抜けている帯の一部（第1.7版）
   }
   if(InpTpEq)
      for(int i = 0; i < ArraySize(g_sLvE); i++)
      {
         double v = d * g_sLvE[i];
         if(v > entry && (v - buf - entry) / R >= InpRRmin) { PushD(up, v); eqNear = MathMin(eqNear, v); }
      }
   ArraySort(up);
   int nu = ArraySize(up);
   double tp;
   bool nearIsEq = false;
   if(nu == 0)
      tp = entry + InpRRdef * R;
   else if(InpTpMode == TPM_NEAREST)
   {
      double nr = up[0];
      nearIsEq = eqNear < DBL_MAX && nr == eqNear;
      tp = (nr - buf - entry) / R > InpRRfar ? entry + InpRRdef * R : nr - buf;
   }
   else
   {
      tp = up[nu - 1] - buf;
      for(int i = 0; i < nu; i++)
         if((up[i] - buf - entry) / R >= InpRRmin) { tp = up[i] - buf; break; }
   }
   double rr = (tp - entry) / R;
   if(rr < InpRRmin) { Skip(SK_RR, t, d == 1 ? h : l, "（" + DoubleToString(rr, 2) + "）"); return; }
   OpenTrade(d, t, entryReal, d * sl, d * tp, R, rr, slType, nearIsEq, d * lvl, r[b1].time);
   g_dir = 0;
}

//--- 確定したばかりの1分足（取りこぼしがあれば古い順に）を進める
void StepPending(datetime curOpen)
{
   long a1 = (long)g_t0 - (long)InpLook * 60, a2 = (long)g_tb;
   datetime from = (datetime)((a1 < a2 ? a1 : a2) - 60);
   MqlRates r[];
   ArraySetAsSeries(r, false);
   int got = CopyRates(_Symbol, PERIOD_M1, from, curOpen - 60, r);
   if(got <= 0) return;
   for(int jj = 0; jj < got && g_dir != 0; jj++)
   {
      datetime t = r[jj].time;
      if(t < g_t0 || t <= g_lastStep || t >= curOpen) continue;
      g_lastStep = t;
      Step(r, jj, t == curOpen - 60);
   }
}

//+------------------------------------------------------------------+
//| 入った後（§8）：含み益 InpBE×R で建値へ。InpHold 時間で手仕舞い   |
//+------------------------------------------------------------------+
void ManagePosition()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(tk == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      double open = PositionGetDouble(POSITION_PRICE_OPEN);
      double sl = PositionGetDouble(POSITION_SL);
      double tp = PositionGetDouble(POSITION_TP);
      long type = PositionGetInteger(POSITION_TYPE);
      datetime ot = (datetime)PositionGetInteger(POSITION_TIME);
      if(TimeCurrent() - ot >= InpHold * 3600)
      {
         if(trade.PositionClose(tk)) { Note("期限で手仕舞い（" + IntegerToString(InpHold) + "時間）"); Log("expire", 0, 0, 0, "", 0, 0, 0, 0, 0, 0, 0, (long)tk); }
         continue;
      }
      if(InpBE <= 0 || sl == 0) continue;
      bool beDone = type == POSITION_TYPE_BUY ? sl >= open : sl <= open;
      if(beDone) continue;
      string gv = "EQB_R_" + IntegerToString((long)tk);
      double R = GlobalVariableCheck(gv) ? GlobalVariableGet(gv) : MathAbs(open - sl);
      if(R <= 0) continue;
      double fav = type == POSITION_TYPE_BUY ? SymbolInfoDouble(_Symbol, SYMBOL_BID) - open : open - SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      if(fav >= InpBE * R)
      {
         if(trade.PositionModify(tk, NormPx(open), tp)) { Note("建値に移した（含み益 " + DoubleToString(fav / R, 2) + "R）"); Log("be", 0, 0, 0, "", open, open, tp, R, 0, 0, 0, (long)tk); }
      }
   }
}

void UpdatePanel()
{
   string s = "EQ Break v1.7  " + _Symbol + "\n";
   s += "1h の確定ブレイク " + IntegerToString(g_nEvent) + "・取引 " + IntegerToString(g_nTrade) + (InpTrade ? "" : "（シグナルだけ）") + "\n";
   string sk = "";
   for(int i = 0; i < SK_COUNT; i++)
      if(g_skip[i] > 0) sk += SK_NAME[i] + " " + IntegerToString(g_skip[i]) + "  ";
   s += "見送り：" + (sk == "" ? "なし" : sk) + "\n";
   if(g_dir != 0)
      s += "待っている：" + DirName(g_dir) + "・水準 " + Px(g_L) + "・" + TimeToString(g_t0 + InpWin * 60, TIME_MINUTES) + " まで\n";
   s += "NY の時：" + IntegerToString(NyHour(TimeCurrent())) + "時（" + EnumToString(InpTz) + "）\n";
   s += g_lastMsg;
   Comment(s);
}

//+------------------------------------------------------------------+
int OnInit()
{
   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(InpSlip);
   trade.SetTypeFillingBySymbol(_Symbol);
   ArrayInitialize(g_skip, 0);
   if(InpTz == TZ_AUTO)
   {
      if(MQLInfoInteger(MQL_TESTER))
         Print("[EQB] テスターでは TZ_AUTO を使えない（GMT が分からない）。NY_PLUS_7 か FIXED_GMT を選ぶこと。いまは NY_PLUS_7 として扱う");
      else
         g_tzOffset = (long)MathRound(((double)((long)TimeTradeServer() - (long)TimeGMT())) / 3600.0) * 3600;
   }
   if(InpLog)
   {
      g_log = FileOpen("EQB_" + _Symbol + ".csv", FILE_WRITE | FILE_CSV | FILE_COMMON | FILE_ANSI, ',');
      if(g_log != INVALID_HANDLE)
         FileWrite(g_log, "kind", "time_utc", "t0_utc", "dir", "L", "reason", "price", "sl", "tp", "R_or_atr", "rr", "lots", "profit", "position", "spread_now", "extra");
      else
         Print("[EQB] 記録のファイルを開けない（", GetLastError(), "）");
   }
   //--- 起動時：過去の 1h をたどって、TP 用の EQ の線の記録を作る（発注しない）
   int cnt = MathMax(InpN + InpK, InpLvN + InpLvK) + 20;
   int avail = Bars(_Symbol, PERIOD_H1) - cnt - 1;
   int first = MathMin(InpLvN, avail);
   for(int s = first; s >= 1; s--) ProcessHour(s, false);
   g_lastH1 = iTime(_Symbol, PERIOD_H1, 1);
   g_lastM1Open = iTime(_Symbol, PERIOD_M1, 0);
   Note("起動：過去 " + IntegerToString(MathMax(first, 0)) + " 時間ぶんの EQ の線を読み込んだ（" + IntegerToString(ArraySize(g_eqL)) + " 本）");
   UpdatePanel();
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   Comment("");
   if(g_log != INVALID_HANDLE) { FileClose(g_log); g_log = INVALID_HANDLE; }
}

//--- 決済を記録する（SL・TP・期限など。研究との突き合わせ用）
void OnTradeTransaction(const MqlTradeTransaction &trans, const MqlTradeRequest &request, const MqlTradeResult &result)
{
   if(g_log == INVALID_HANDLE || trans.type != TRADE_TRANSACTION_DEAL_ADD) return;
   if(!HistoryDealSelect(trans.deal)) return;
   if(HistoryDealGetString(trans.deal, DEAL_SYMBOL) != _Symbol || HistoryDealGetInteger(trans.deal, DEAL_MAGIC) != InpMagic) return;
   long entryType = HistoryDealGetInteger(trans.deal, DEAL_ENTRY);
   if(entryType != DEAL_ENTRY_OUT && entryType != DEAL_ENTRY_OUT_BY) return;
   long why = HistoryDealGetInteger(trans.deal, DEAL_REASON);
   string rs = why == DEAL_REASON_SL ? "SL" : (why == DEAL_REASON_TP ? "TP" : (why == DEAL_REASON_EXPERT ? "EA" : IntegerToString(why)));
   double pnl = HistoryDealGetDouble(trans.deal, DEAL_PROFIT) + HistoryDealGetDouble(trans.deal, DEAL_COMMISSION) + HistoryDealGetDouble(trans.deal, DEAL_SWAP);
   Log("exit", 0, 0, 0, rs, HistoryDealGetDouble(trans.deal, DEAL_PRICE), 0, 0, 0, 0, HistoryDealGetDouble(trans.deal, DEAL_VOLUME), pnl,
       HistoryDealGetInteger(trans.deal, DEAL_POSITION_ID));
}

void OnTick()
{
   //--- 1) 1h の確定（取りこぼした時間があれば古い順に。最新の1本だけを取引の対象にする）
   datetime h1 = iTime(_Symbol, PERIOD_H1, 1);
   if(h1 != 0 && h1 != g_lastH1)
   {
      int sh = g_lastH1 == 0 ? -1 : iBarShift(_Symbol, PERIOD_H1, g_lastH1, true);
      if(sh < 2) sh = 2;
      for(int s = sh - 1; s >= 1; s--) ProcessHour(s, s == 1);
      g_lastH1 = h1;
      UpdatePanel();
   }
   //--- 2) 入った後の管理
   ManagePosition();
   //--- 3) 新しい1分足：確定した1分足で、きっかけを見る
   datetime m1 = iTime(_Symbol, PERIOD_M1, 0);
   if(m1 != 0 && m1 != g_lastM1Open)
   {
      g_lastM1Open = m1;
      if(g_dir != 0) StepPending(m1);
      UpdatePanel();
   }
}
//+------------------------------------------------------------------+
