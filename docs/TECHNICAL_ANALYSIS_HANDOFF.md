# Technical Analysis — Codex Handoff

**Owner:** Raja (Rajagopal Parthasarathi)  
**As of:** 31 December 2026 (Asia/Kolkata)  
**Project:** Nifty 100 EOD paper-trading agent  
**Status:** Lessons 1–3 taught; Lessons 1–2 assessed; Lesson 3 assessment awaiting answers; Lessons 4–7 pending.  
**Purpose:** A standalone learning and engineering specification. Do not treat this document as a validated trading system or an instruction to deploy real capital.

## 1. Read this first

Build a deterministic, auditable end-of-day swing-trading research engine for Indian equities. The agent should identify and explain candidate setups, apply explicit qualification and portfolio constraints, simulate trades, and measure whether the rules have any out-of-sample edge. It must be able to return **NO TRADE**. An LLM may explain the evidence; it must never invent market data, decide a trade, alter risk numbers, or override failed gates.

### Evidence labels

| Label | Meaning |
|---|---|
| **RETRIEVED** | Recovered from the earlier tutoring conversation or directly visible user-supplied context. |
| **PROJECT CONTEXT** | Previously recorded project intent or documented prototype behavior, not evidence of profitability. |
| **DEFINITION** | Mathematical or semantic definition; correctness can be unit-tested. |
| **ILLUSTRATIVE** | Teaching example, convention, or candidate threshold. Not an accepted profitable rule. |
| **PROPOSED** | New implementation/testing guidance supplied in this handoff. Review before making it a strategy contract. |
| **PENDING** | Not yet taught, assessed, specified, or validated. |

**Important distinction:** A detector can be correctly implemented according to its definition without having any predictive value. A strategy rule is empirically validated only after predefined, leakage-free, cost-aware tests on unseen data. No such validation was recovered for the lesson strategies or existing prototype.

### Product boundary

- **RETRIEVED / PROJECT CONTEXT:** Nifty 100, daily (EOD) bars, paper trading, CLI-first, long/short/no-trade, historical project starting simulation capital ₹5,00,000.
- Use the Nifty 100 target stated in the present request. An older repository and mobile specification use Nifty 50. Treat that as a baseline, not the current universe or a new requirement for a mobile UI.
- ₹5,00,000 is a **simulation budget** from the prior paper-trading project context, not an instruction to fund a live account. Make it configurable and confirm against the current repo.
- Daily EOD analysis, no automatic real brokerage orders. An overnight short simulation is hypothetical until its instrument, financing, borrow/availability constraints, costs and applicable trading rules are explicitly specified. Do not imply that a simulated equity short can necessarily be executed or carried overnight in a cash account.
- Avoid importing US small-cap momentum/scalping parameters directly into Indian EOD trading. Different universe, time horizon, execution conditions and cost structure.
- Do not let this handoff overwrite the user's separate learning conversation or assume completion of later lessons.

## 2. Source provenance and recovery limits

### 2.1 Prior learning conversation

- **RETRIEVED:** “Technical Analysis Guide” (conversation reference `c178319703` in recent conversation context; retrieval also returned excerpts labeled `c0`), 30–31 December 2026.
- The conversation began with the user pasting a Ross Cameron video transcript and asking to learn technical analysis visually, then requesting structured assessments and Lessons 2 and 3.
- Retrieved lesson summaries, assessment scores, specific formulas, examples and some heuristics are preserved below. The complete original messages, original quiz wording, lesson diagrams, full video transcript, original video URL/title and planned Lesson 5–7 titles were not returned in accessible retrieval results.
- No missing transcript text, quiz questions or source-specific thresholds are invented. Newly authored algorithms and practice questions are explicitly marked.

### 2.2 Original Ross Cameron transcript — available source excerpt

**RETRIEVED, verbatim fragment visible in the earlier user message** (ends where the available conversation excerpt truncates; not the full transcript):

> welcome to today's Deep dive into the world of technical analysis in today's episode I'm going to teach you how to read Candlestick charts so you can make accurate predictions about which direction the price is going to go in and I'm going to use some of my trades today as a case study of the strategies and the techniques that I use personally in my own trading I am sitting up right now $34,000

The retrieved conversation references a longer transcript, but did not return its text. Do not reconstruct it. If the complete user-pasted transcript is later provided, append it as a source annex and trace any strategy rules extracted from it.

**RETRIEVED lesson interpretation, not verbatim transcript:** Ross's instructional framework emphasized price action, high relative volume, a strong impulse followed by a pullback on contracting volume, a candle-over-candle trigger above the prior candle's high, and invalidation below the pullback low. His examples concern intraday momentum trading. Transfer the concepts, not the claimed profit or his specific thresholds. A trader's reported P&L is not evidence that the approach generalizes.

### 2.3 Existing project baseline — distinct from Ross's lessons

Earlier supplied project artifacts:

- [repomix-output(3).md](https://chatgpt.com/library?file_id=libfile_1f59f5015c1c8191a585854ddce4942c&account_id=personal), 29 November 2026: snapshot of experimental Python trading analyst agent; the directory tree includes data, patterns, strategy, backtest, paper trading and LLM modules.
- [MOBILE_APP_SPEC.md](https://chatgpt.com/library?file_id=libfile_053459e97e748191afba1efb005b9104&account_id=personal), version 4, 16 November 2026: explicitly explains that the prototype was never operational/production-validated, and requires separately reviewed rules and tests. Its historic Nifty 50 mobile scope does not supersede the present Nifty 100 CLI scope.

Historical project architecture: `Market Data → Normalizer → Technical Analysis → Qualification Gates → Trade Plan → Backtest / Streamlit / LLM`. Existing directories and types are reuse candidates, not instructions to copy an unverified implementation.

## 3. Learning progress and assessment

| Lesson | Topic | Status | Evidence |
|---|---|---|---|
| 1 | Candlesticks / OHLC fundamentals | Taught, assessed | 4/5 (80%) |
| 2 | Candlestick patterns | Taught, assessed | 4/5 (80%) |
| 3 | Price action and market structure | Taught, assessment open | Six questions issued; no answers retrieved |
| 4 | Technical indicators | PENDING | Recovered title and syllabus: SMA/EMA, VWAP, MACD, RSI, ATR, relative volume |
| 5 | Original title not recovered | PENDING | Proposed topic: setup construction, entries and exits |
| 6 | Original title not recovered | PENDING | Proposed topic: risk and portfolio management |
| 7 | Original title not recovered | PENDING | Proposed topic: systematic backtesting and agent integration |

Proposed Lessons 5–7 titles are placeholders, not recovered syllabus. The user should continue learning in the original tutoring context.

### Lesson 1 assessment (RETRIEVED)

| Question | Raja's answer | Expected answer | Result |
|---|---|---|---|
| Q1 | A | B | Incorrect |
| Q2 | C | C | Correct |
| Q3 | B | B | Correct |
| Q4 | C | C | Correct |
| Q5 | D | D | Correct |

**Feedback:** A green candle with close ₹102 and high ₹115 can signal substantial rejection of higher prices. Green is the net outcome of open-to-close movement; the candle shape adds information about the intrabar price excursion. Do not infer sustained buyer control from color alone.

### Lesson 2 assessment (RETRIEVED)

| Question | Raja's answer | Expected answer | Result |
|---|---|---|---|
| Q1 | B | B | Correct |
| Q2 | B | B | Correct |
| Q3 | D | C | Incorrect |
| Q4 | D | D | Correct |
| Q5 | A | A | Correct |

**Feedback:** A bullish engulfing candle with low volume can still be geometrically a bullish engulfing pattern. Volume is a contextual qualification feature; it does not erase the pattern's geometry. Separate `pattern_exists` from `qualified_signal`.

**Combined assessed result:** 8/10 (80% across Lessons 1–2). This evaluates conceptual understanding only, not trading performance. Original question wording was not retrieved; do not infer or invent the remaining question prompts.

### Lesson 3 assessment (RETRIEVED)

Six questions were presented; their exact wording and answers were not recovered. Do not score Lesson 3 or mark it passed. For a separate fresh check, use the following **PROPOSED** prompts (not the original quiz):

1. A bar is a five-bar pivot candidate on session T. When can it first become a tradable confirmed pivot?
2. Does a wick above resistance with a close below it necessarily imply a confirmed bullish break?
3. Which previously confirmed swing is protected in an uptrend, and what does breaking it imply?
4. Calculate the retracement of an impulse from ₹100 to ₹120 with a pullback to ₹112.
5. Calculate R:R for entry ₹1,068, stop ₹1,044, target ₹1,080. Why might a seemingly attractive setup be rejected?
6. How would you encode a range and a false breakout without relying on future data?

Expected concepts: T+2; no (depends on defined break policy); protected higher low, warning of structure change rather than guaranteed reversal; 40%; 0.5:1; zones and causal break/re-entry rules.

## 4. Lesson 1 — Candlesticks and OHLC fundamentals

### 4.1 Price representation and visual intuition

Each completed bar has open O, high H, low L, close C and volume V for the same time interval.

```text
           H  high
           │  upper wick (excursion above body)
      ┌────┴────┐
      │         │ C  close (bull candle)
      │  body   │
      │         │ O  open
      └────┬────┘
           │  lower wick
           L  low

For a bearish candle, O is the upper body edge and C the lower.
```

A bar captures the extremal prices and start/end prices; it does **not** record the full price path, whether the high or low happened first, the order book, or participants' intent. Long wicks indicate a return from an extreme, not proof of manipulation or future direction.

### 4.2 Feature formulas

**RETRIEVED / DEFINITION:**

| Feature | Formula |
|---|---|
| Real body | `B = abs(C - O)` |
| Total range | `R = H - L` |
| Upper wick | `U = H - max(O, C)` |
| Lower wick | `D = min(O, C) - L` |
| Bullish | `C > O` |
| Bearish | `C < O` |
| Neutral | `C == O` |
| Body ratio | `B / R` |
| Upper wick ratio | `U / R` |
| Lower wick ratio | `D / R` |
| Relative body | `B / ATR` |

**PROPOSED implementation definitions** (consistent with the lessons):

- Close location value: `CL = (C - L) / R` on [0,1]. Near 1 = close near high; near 0 = near low. Undefined for R=0.
- Relative volume: `RVOL_t = V_t / mean(V_{t-n}, ..., V_{t-1})`. Use completed preceding sessions only; reject if the denominator is zero or history insufficient. The choice of n is a tunable hypothesis.
- True range: `TR_t = max(H_t-L_t, abs(H_t-C_{t-1}), abs(L_t-C_{t-1}))`; ATR is a documented rolling or Wilder smoothing of TR. Detailed indicator study is pending Lesson 4.
- Day-over-day price change `(C_t/C_{t-1}-1)`; gap `(O_t/C_{t-1}-1)`. Neither is the same as candle color.
- Invariant: `B+U+D=R` up to numerical precision.

Validate finite numeric prices and volume, H >= max(O,C), L <= min(O,C), H >= L, positive equity prices, nonnegative volume. Zero-range bars are not normal pattern evidence. Ratio features become null, not fabricated zeros; downstream qualification should handle them explicitly. Reject or quarantine malformed bars. Avoid silently rounding until execution/formatting.

**ILLUSTRATIVE constructed example:** O=₹100, H=₹115, L=₹99, C=₹102. B=2; R=16; U=13; D=1; body ratio=12.5%; upper wick=81.25%; CL=18.75%. Despite the green body, the close is near the low and price did not retain most of the upward excursion. The earlier assessment specifically recovered H=₹115 and C=₹102; O and L here were added for demonstration.

### 4.3 Deterministic feature extraction (PROPOSED pseudocode)

```python
def candle_features(o, h, l, c, v):
    validate_ohlcv(o, h, l, c, v)
    body = abs(c - o)
    span = h - l
    upper = h - max(o, c)
    lower = min(o, c) - l
    return {
        "body": body, "range": span,
        "upper_wick": upper, "lower_wick": lower,
        "direction": "BULL" if c > o else "BEAR" if c < o else "NEUTRAL",
        "body_ratio": body / span if span > 0 else None,
        "upper_wick_ratio": upper / span if span > 0 else None,
        "lower_wick_ratio": lower / span if span > 0 else None,
        "close_location": (c - l) / span if span > 0 else None,
    }
```

Teach the engine to record features rather than predict a direction solely from candle colors. Compare size with recent ATR, context with preceding trend, and volume with preceding baseline.

## 5. Lesson 2 — Candlestick patterns

### 5.1 Pattern geometry versus qualification

Candlestick patterns summarize one or more bars. The same shape can have different labels/interpretations depending on prior context. Keep geometry detection pure. A context module assigns interpretation, and qualification is a separate strategy layer.

| Shape or pattern | Geometry / context | Evidence status |
|---|---|---|
| Hammer | Small body, prominent lower wick; after a downtrend | RETRIEVED: B>0, D >= 2B, U <= 0.3B |
| Hanging man | Same lower-wick shape, after uptrend | RETRIEVED context distinction |
| Shooting star | Small body, prominent upper wick; after uptrend | RETRIEVED concept; mirrored numeric rule below proposed |
| Inverted hammer | Same upper-wick shape, after downtrend | RETRIEVED concept |
| Doji | O approximately equals C | RETRIEVED concept; epsilon convention proposed |
| Bullish engulfing | Prior bearish, current bullish, current real body covers prior real body | RETRIEVED inclusive body boundaries |
| Bearish engulfing | Prior bullish, current bearish, current real body covers prior real body | Symmetric implementation proposed |
| Marubozu | Large real body, tiny/no shadows | Additional historical project pattern; threshold not recovered from lessons |
| Spinning top | Relatively short real body, wicks on both sides | Additional candidate pattern; threshold not established |

An engulfing pattern concerns *bodies*, not necessarily the previous bar's high and low. A wick-only breakout does not satisfy the defined body-engulf condition.

### 5.2 Geometry detectors

**RETRIEVED** hammer heuristic (illustrative, not validated):

```python
def lower_wick_shape(f, min_long_wick_to_body=2.0, max_short_wick_to_body=0.3):
    return (f["range"] > 0 and f["body"] > 0
            and f["lower_wick"] >= min_long_wick_to_body * f["body"]
            and f["upper_wick"] <= max_short_wick_to_body * f["body"])
```

**PROPOSED** mirrored upper-wick rule and doji ratio:

```python
def upper_wick_shape(f, min_long_wick_to_body=2.0, max_short_wick_to_body=0.3):
    return (f["range"] > 0 and f["body"] > 0
            and f["upper_wick"] >= min_long_wick_to_body * f["body"]
            and f["lower_wick"] <= max_short_wick_to_body * f["body"])

def is_doji(f, max_body_ratio=0.05):
    return f["range"] > 0 and f["body_ratio"] <= max_body_ratio
```

The 5% doji convention is a candidate and is also consistent with the historic repo snapshot. The mirrored 0.3 rule is offered as an explicit candidate; do not silently substitute the prototype's upper/lower wick divided by total range rule.

**RETRIEVED bullish definition; PROPOSED symmetric bearish implementation:**

```python
def bullish_engulfing(prev, cur):
    return (prev.close < prev.open and cur.close > cur.open
            and cur.open <= prev.close and cur.close >= prev.open)

def bearish_engulfing(prev, cur):
    return (prev.close > prev.open and cur.close < cur.open
            and cur.open >= prev.close and cur.close <= prev.open)
```

Boundary policy: inclusive engulfing accepts exact equality of body edges. If strict engulfing is investigated, use a separately named policy and test it. Do not require volume in any of these geometry functions. Zero-body doji and invalid/unavailable input should never cause division by zero or masquerade as an ordinary engulfing bar.

### 5.3 Context and signal qualification

A geometric hammer after a downtrend may be assigned bullish reversal context; after an uptrend the same shape is a hanging man. If trend is unknown or ranging, preserve the raw shape but avoid forcing a directional contextual label. Similarly, an engulfing detector may identify geometry in any regime; contextual trend may qualify or reject that direction.

**ILLUSTRATIVE:** Prior O=105, C=100 (bear); current O=99, C=107 (bull). Current body covers [100,105] even if current volume is only 60% of its recent baseline. Thus `pattern_exists=true`; a configured minimum RVOL of 1.0 could make `qualified_signal=false`. This is precisely the separation emphasized in the Lesson 2 feedback.

Suggested record:

```json
{
  "symbol": "EXAMPLE",
  "pattern_exists": true,
  "geometry": "BULLISH_ENGULFING",
  "contextual_label": "BULLISH_REVERSAL_CANDIDATE",
  "prior_trend": "DOWN",
  "relative_volume": 0.6,
  "qualified_signal": false,
  "failed_gates": ["VOLUME_BELOW_CONFIGURED_MINIMUM"],
  "decision": "NO_TRADE",
  "rule_status": "ILLUSTRATIVE"
}
```

Evaluate multiple candidate patterns if detectors overlap; define deterministic precedence or keep all candidate evidence rather than using arbitrary last-write wins. Pin all thresholds with units, denominator, boundary behavior and version.

### 5.4 Ross-style momentum/pullback candidate (RETRIEVED concept)

```text
    impulse        pullback        continuation candidate
        /\
       /  \           ┌ trigger = break above prior candle high
      /    \__       /
     /        \_____/
                  └ invalidation = pullback low
```

Conceptual recipe:
1. Identify an impulse with relatively elevated volume.
2. Identify a pullback (counter-move) with potentially contracting volume.
3. Watch for price crossing the preceding candle high for a bullish continuation candidate; reverse for bearish variant (new proposal).
4. Invalidate below the pullback low. The high/low trigger is distinct from a fill price.
5. Determine whether reward, costs and portfolio risk make the plan viable.

Do not copy an intraday trigger directly into EOD. In daily simulation, a trigger can be a next-session stop order or an EOD close-confirmed event followed by a next-session order. These are different strategies; compare separately. A high seen in an already completed signal bar does not entitle the simulator to fill earlier in that bar.

## 6. Lesson 3 — Price action and market structure

### 6.1 Swing structure

| Abbrev. | Meaning | Comparison |
|---|---|---|
| HH | Higher high | Confirmed swing high > preceding confirmed swing high |
| HL | Higher low | Confirmed swing low > preceding confirmed swing low |
| LH | Lower high | Confirmed swing high < preceding confirmed swing high |
| LL | Lower low | Confirmed swing low < preceding confirmed swing low |

```text
UPTREND                   DOWNTREND                 RANGE
        HH2                  H1                     ───── resistance zone
       /  \                 /  \     LH
    HH1    HL2                 \___/  \                 /\    /\
   /  \   /                           LL               /  \__/  \
 HL1   \_/                              \              ───── support zone
```

Trend is a sequence of structure events, not a single green/red candle. A state machine may represent UP, DOWN, RANGE, UNKNOWN/TRANSITION. Require sufficient confirmed swings before assigning direction; two HH/HL comparisons may support an uptrend and LH/LL a downtrend, but the precise tie, state transition, alternating-pivot and range rules must be documented.

### 6.2 Causal swing high / swing low detection

**RETRIEVED:** five-candle pivot with two preceding and two succeeding bars; a pivot at T is confirmed only at T+2. This avoids look-ahead bias when events are emitted at their information availability date.

**PROPOSED precise implementation:** use a strict local extremum as a first convention; equal-high/low plateaus require an explicit alternative policy. Persist both the pivot timestamp and the confirmation timestamp.

```python
def confirmed_pivots_at(bars, now, left=2, right=2):
    i = now - right
    if i - left < 0 or i + right > now:
        return []
    peers = [bars[j] for j in range(i-left, i+right+1) if j != i]
    result = []
    if all(bars[i].high > b.high for b in peers):
        result.append(Pivot("HIGH", bars[i].high, pivot_at=bars[i].date,
                            confirmed_at=bars[now].date))
    if all(bars[i].low < b.low for b in peers):
        result.append(Pivot("LOW", bars[i].low, pivot_at=bars[i].date,
                            confirmed_at=bars[now].date))
    return result
```

A bar can be both a high and a low pivot (wide outside bar); preserve events or define deterministic ambiguity handling. Do not resolve ordering from OHLC alone. Visualization may draw a marker at pivot date T, but the decision engine and backtester must not consume it before T+2. Prevent future information leaks from centered windows, shift(-n), future-filled values, retrospective labels or full-sample clustering.

**Test case:** highs [100, 105, 110, 106, 103], sessions 0–4 → high pivot 110 at 2, first available at 4. A decision at session 3 must not see it.

### 6.3 Support and resistance

**RETRIEVED examples:** resistance at ₹110; support at ₹100 interpreted as a zone ₹99–₹101.

These are regions where past price reaction may matter, not guaranteed barriers. Zones can be formed from confirmed pivot clusters or repeated rejections. Use only events available as of the evaluation timestamp. Price crossing a zone can turn prior resistance into potential support or prior support into potential resistance; test retests explicitly.

**PROPOSED zone algorithm:**

1. Collect confirmed pivots within a bounded historical lookback ending at t.
2. Cluster comparable levels using configurable absolute/percentage or ATR-scaled tolerance; record exact tolerance formula. Never use future pivots.
3. Create zone center (median level), lower/upper bounds, touch count, last touch, first known time, pivot IDs, age and breakout state.
4. Treat repeated adjacent bars as one touch if necessary to avoid overcounting. Preserve support and resistance candidate types separately.
5. Evaluate proximity, break and retest causally. Require a relevant stop/target geometry rather than automatically trusting the nearest zone.

A zone of ₹99–₹101 is an illustration, not a universal ±1% rule. Test several zone conventions, comparing number of candidates, sensitivity and one-sided outcomes.

### 6.4 Break of structure (BOS) and change of character (CHoCH)

**RETRIEVED:** In an uptrend, a break above a prior swing high is BOS (continuation); breaking the protected higher low is CHoCH (potential change). Mirror in a downtrend: BOS below relevant swing low; CHoCH above protected lower high. These are analytical labels, not guaranteed moves.

**PROPOSED event policy:** Start with a completed-close break. Wick-based breaks and minimum buffers are separately versioned candidate policies.

```python
def classify_break(close, state, levels, buffer=0.0):
    # levels and state were available before this bar was evaluated.
    if state == "UP":
        if close < levels.protected_hl - buffer:
            return "BEARISH_CHOCH"
        if close > levels.prior_swing_high + buffer:
            return "BULLISH_BOS"
    elif state == "DOWN":
        if close > levels.protected_lh + buffer:
            return "BULLISH_CHOCH"
        if close < levels.prior_swing_low - buffer:
            return "BEARISH_BOS"
    return None
```

Implement missing-level checks and crossing/state tracking: emit one event per broken level rather than a new BOS on every close above it. A protected swing is the last relevant confirmed opposing swing preceding a confirmed continuation break in the active trend, not automatically any local low/high. Specify selection rules, as-of time, close strictness and level freshness. A CHoCH should mark TRANSITION; require further structure evidence before declaring reversal. For ranges, log range breaks separately. If both directional wick breaks occur within one bar, treat sequence as unknown unless finer-grained data resolve it.

### 6.5 False breakouts and liquidity

A move above resistance followed by a return into the range is a failed-break candidate; a wick above resistance that closes below it may represent rejection rather than a close-confirmed BOS. Define observable failure horizon and event timestamps (e.g., within k completed sessions, parameter not settled). Do not label a break as false at the original timestamp using tomorrow's outcome.

**RETRIEVED:** ₹500 round-number liquidity example. Stops and orders may cluster near obvious highs, lows or psychologically salient prices; liquidity concepts interpret possible market mechanics but OHLCV data do not reveal actual resting orders or participant intentions. Record observable events such as sweep-and-close-back rather than attributing manipulation.

### 6.6 Impulse and pullback depth

**RETRIEVED:** for a bullish impulse from swing low L to high H and subsequent pullback low P,

```text
depth = (H - P) / (H - L)
percent = depth * 100
```

If H <= L the impulse is undefined. For bearish impulse high H to low L and bounce high P, proposed symmetric formula: `depth = (P - L)/(H - L)`. A depth >1 signals retracement beyond the origin, not a normal continuation pullback. Negative depth signals inconsistent leg definitions; do not silently clamp.

- Recovered example: ₹100 → ₹120 → ₹112: (120−112)/(120−100)=0.40=40%.
- Recovered walkthrough: ₹995 → ₹1,080 → ₹1,045: 35/85=41.18% (about 41.2%).

Retracement percentage by itself does not define a profitable entry. Volume changes, trend structure, location, invalidation and expected reward are contextual candidates. Do not assume Fibonacci bands or any maximum depth not actually specified.

### 6.7 Risk/reward and rejected example

**DEFINITION:** long risk/share = entry − stop; reward/share = target − entry. Short risk/share = stop − entry; reward/share = entry − target. Require positive risk and reward; `reward_to_risk = reward/risk`. This is prospective gross payoff geometry, not expected value.

**RETRIEVED walkthrough:**

| Field | Value |
|---|---:|
| Impulse low → high | ₹995 → ₹1,080 |
| Pullback low | ₹1,045 |
| Pullback depth | 41.2% |
| Candidate entry | ₹1,068 |
| Stop | ₹1,044 |
| Target | ₹1,080 |
| Gross risk/share | ₹24 |
| Gross reward/share | ₹12 |
| Reward:risk | 0.5:1 |

Even if the chart pattern is appealing, this plan offers only ₹0.50 gross reward per ₹1 of planned risk. Under an illustrative min R:R of 1.5 it is rejected. No amount of attractive candle geometry changes this arithmetic. Actual realized loss can exceed the planned stop risk, especially with gaps.

## 7. Candidate strategy parameter registry — do not promote to validated rules

The table below resolves two source families without pretending they are identical. The tutoring heuristic and historic prototype are different specifications. They may use different denominators or prior trend definitions.

| Parameter | Value or candidate | Provenance / status |
|---|---|---|
| Timeframe | 1 completed daily session | Project scope |
| Universe | Nifty 100 point-in-time membership | Current requested scope |
| Initial virtual equity | ₹500,000 | Prior project context, configurable |
| Swing window | 2 left + 2 right | Retrieved lesson convention; illustrative |
| Hammer long wick | lower wick >= 2 × body | Retrieved lesson heuristic; illustrative |
| Hammer short wick | upper wick <= 0.3 × body | Retrieved lesson heuristic; illustrative |
| Prototype hammer shorter shadow | upper shadow / total range <= 0.10 | Historical contextual rule reported in retrieval; *not* same denominator |
| Doji body ratio | <= 0.05 | Historic prototype / proposed detector; illustrative |
| Engulfing | inclusive body coverage | Retrieved geometry definition |
| Prior trend | confirmed swing structure; exact classifier pending review | Proposed |
| Relative volume baseline | preceding 10 sessions; min RVOL 1.0 as candidate | Historical prototype 10-day average; preceding-only definition proposed |
| Zone/stop proximity | 4% candidate | Historical prototype, precise denominator to verify |
| Minimum gross reward:risk | 1.5 | Historical prototype; illustrative |
| Virtual risk/trade cap | 0.5% of equity | Historical prototype; illustrative |
| Virtual max position notional | 10% of equity | Historical prototype; illustrative |
| Virtual max simultaneous positions | 5 | Historical prototype; illustrative |
| MACD/RSI sizing multiplier | 1.25 historically reported | Not approved; leave disabled pending Lesson 4 and risk review |
| Entry buffer, stop buffer, maximum hold, slippage, costs | TBD and individually configurable | Proposed; not retrieved as approved rules |

No row here is a recommendation for real investment. Values are experimental defaults or semantics for reproducible paper simulation only. Before activating a strategy, record `strategy_id`, `version`, `parameter_set_id`, source provenance, exact formulas, units, review state, data version, validation report and approval status. Keep risk caps absolute across all multipliers.

## 8. Agent architecture and implementation contract

### 8.1 Architecture

```text
Point-in-time universe  ──┐
                         ▼
Market calendar + OHLCV Loader → Raw cache → Normalizer/Quality gates
                                        ▼
                              As-of daily data snapshot
                                        ▼
                         Candle features & geometry detectors
                                        ▼
                  Confirmed pivots / trend / zones / BOS / CHoCH
                                        ▼
                  Contextual candidate generator (several hypotheses)
                                        ▼
                  Qualification gates + trade-plan builder (pure)
                                        ▼
                         Portfolio risk & simulated execution
                                  ┌─────┴─────┐
                                  ▼           ▼
                           Backtest engine  Paper ledger
                                  └─────┬─────┘
                                        ▼
                           CLI / reports / optional LLM
                                        ▼
                           Audit trail / review / metrics
```

**PROJECT CONTEXT:** Historic ordered gates: Pattern → Prior Trend → Volume → S/R → Dow Structure → R:R >= 1.5 → MACD/RSI (confirmatory). These are historic methodology, not automatically valid for every continuation or reversal strategy. Use candidate-specific mandatory and confirmatory gates rather than requiring contradictory trend conditions.

**PROPOSED:** Version initial strategies separately:
- `hammer_reversal_v0` and `engulfing_reversal_v0`: geometry + appropriate prior context, location, qualified plan.
- `pullback_continuation_v0`: established direction, observable impulse/pullback, trigger, invalidation, target.
- `structure_break_v0`: confirmed level and explicit breakout rule; optional separate retest variant.
- Mirror shorts only as clearly labeled synthetic simulations with defined assumptions. Use NO_TRADE when unqualified.

### 8.2 Reuse the actual project before writing code

Inspect the target working repository, AGENTS.md, tests, config, existing schemas, dependency manager and data integration. Do not build a duplicate codebase. Historic paths may differ from current implementation.

| Layer | Historic names / proposed integration |
|---|---|
| Universe/config | `config/strategy.yaml`, `config/nifty50.csv` → introduce configurable Nifty 100 point-in-time source without breaking existing Nifty 50 runs |
| Data | `models/market.py`, `DataLoader`, `data/adapters/`, `data/normalizer.py`, `data/cache.py`, `normalize_ohlcv` |
| Features/patterns | `patterns/candle_utils.py`, `patterns/single_candle.py`, `patterns/multi_candle.py`, `patterns/trend.py`, `patterns/support_resistance.py`, `patterns/dow.py`, `patterns/volume.py`; add structure/pivot detectors as needed |
| Indicators | Existing `indicators/`; defer new indicator gates pending Lesson 4 |
| Strategy | `strategy/qualification.py`, `strategy/risk.py` or `position_sizing.py`, `strategy/scanner.py`, `strategy/exit_rules.py` |
| Contracts | `PatternResult`, `TradeAnalysis`, `RejectionReason`, `TradePlan`, `ScanResult` |
| Backtest | `backtest/engine.py`, `metrics.py`, `reports.py`, `run.py` |
| Paper | `paper/positions.py`; historical JSON ledger `data/journal/trades.json`; prefer transaction-safe local persistence for new implementation if necessary |
| CLI | Proposed interface; reuse existing CLI or UI adapter; do not require Streamlit/mobile for MVP |
| Explanation | `llm/analyst.py`, `llm/prompts.py`; optional and downstream only |
| Tests | Existing `tests/` plus deterministic synthetic fixtures |

Favor pure functions and typed data contracts. Pandas/polars are optional depending on the repo; no ML model needed. Local Parquet for immutable historical market data and SQLite for transactional journal are reasonable choices, not mandates. Make commands work without LLM keys/network for offline fixtures.

### 8.3 Required contracts and semantics

- `DailyBar(symbol_id, exchange, session_date, open, high, low, close, volume, adjustment_policy, source, available_at, ingested_at)`.
- `UniverseMembership(symbol_id, index_id, effective_from, effective_to, source_version)`.
- `CandleFeatures`: raw bar references, ratios, validity flags, optional ATR/RVOL; keep raw and derived values.
- `PatternResult`: geometry label, exists flag, date interval, feature evidence, parameter version, context/direction optional.
- `Pivot`: kind, price, pivot_at, confirmed_at, detector version.
- `StructureState`: as_of, confirmed swings, direction, protected levels, zones, event IDs and event availability.
- `Candidate`: strategy, direction, signal date, feature references, intended order type, expiration, trigger, stop, target hypothesis.
- `GateResult`: id, mandatory/confirmatory flag, pass/fail/not-applicable/unknown, observed value, operator, threshold, explanation, evidence reference.
- `TradePlan`: candidate ID, side, trigger, planned entry reference, stop, target, cost estimates, gross/net R:R, allowed quantity, sizing inputs, strategy/data version, validity window.
- `OrderIntent`, `SimulatedFill`, `Position`, `LedgerEvent`: order timestamps, price, size, fee, cash/exposure changes, realized/unrealized P&L, exit reason and execution assumption.
- `Decision`: LONG, SHORT (synthetic), or NO_TRADE plus explicit status (e.g. NO_PATTERN, REJECTED, QUALIFIED, DATA_UNAVAILABLE). NO_TRADE due to low quality is not the same as no candidate.

**PROPOSED example output** (based on Lesson 3's rejected walkthrough, not real market data):

```json
{
  "symbol": "EXAMPLE",
  "signal_date": "2026-12-30",
  "strategy_id": "pullback_continuation_v0",
  "status": "REJECTED",
  "decision": "NO_TRADE",
  "pattern_exists": true,
  "data_quality": "ILLUSTRATIVE_FIXTURE",
  "evidence": {
    "impulse_low": 995.0,
    "impulse_high": 1080.0,
    "pullback_low": 1045.0,
    "pullback_depth": 0.4117647059
  },
  "plan_candidate": {
    "direction": "LONG",
    "entry_reference": 1068.0,
    "stop": 1044.0,
    "target": 1080.0,
    "risk_per_share": 24.0,
    "reward_per_share": 12.0,
    "gross_reward_to_risk": 0.5
  },
  "gates": [
    {
      "id": "MIN_REWARD_RISK",
      "mandatory": true,
      "value": 0.5,
      "op": ">=",
      "threshold": 1.5,
      "status": "FAIL"
    }
  ],
  "simulated_order": null
}
```

### 8.4 Data integrity and scheduling

- Use a market-data provider adapter, with documented license/access, timestamps and corporate-action methodology. Do not assume a public finance endpoint is accurate or complete. No data-provider-specific dependency in domain logic.
- Store exchange session date with Asia/Kolkata interpretation. Use actual exchange calendar (holidays/special sessions), and ingest after completed EOD data are available. Exclude incomplete/stale sessions. Make scheduling configurable and idempotent rather than assuming a fixed server-clock time.
- Persist raw OHLCV and transformed data/version, adjustment factors and a consistent execution-price policy. Do not combine adjusted close with unadjusted open/high/low. Handle splits/dividends and outstanding positions without artificial gains or losses; record treatment of cash dividends.
- Handle delistings, mergers, symbol changes and missing/suspended trading; never forward-fill a missing OHLCV bar into a tradable one.
- For historical Nifty 100 backtests, use membership as of each date. If only today's list is available, mark results survivorship-biased and exploratory. Do not present as robust historical universe evidence.
- Re-run with exact snapshot/data hash and as-of cutoff. A data correction should create a traceable revision, not change historical journal events invisibly.
- Daily orchestration: ingest and validate, process outstanding paper orders/exits for the completed session, mark equity, compute newly available signals, allocate candidates, queue eligible next-session intents, generate report. Use stable run/event IDs and atomic ledger updates to avoid duplicate fills on retry.

### 8.5 Trade plans, sizing and execution assumptions

**DEFINITION:** Let E = current virtual account equity, r = fraction of equity risked, d = abs(entry-stop), and c = estimated adverse execution cost per share. A simple candidate risk limit is:

```text
risk_budget = E * r
qty_risk    = floor(risk_budget / (d + c))
qty_notional = floor((E * max_position_fraction) / entry)
quantity = max(0, min(qty_risk, qty_notional, qty_cash_or_margin,
                     qty_liquidity, qty_portfolio_limit))
```

Reject invalid topology, zero/tiny stop distance, nonpositive/invalid cost-adjusted payoff, insufficient buying power or quantity zero. For quantities account for lot size and fixed charges with a conservative solvable cost model; do not claim c captures every possible gap. Include reserved risk from open positions and pending orders, correlated exposure caps, cash and notional limits. Portfolio equity and position size must use only available valuations.

**ILLUSTRATIVE arithmetic:** E=₹500,000; r=0.005 → ₹2,500 budget. Entry ₹500, stop ₹490, no costs → 250 shares by risk; max notional 10% = ₹50,000 → 100 shares. Thus 100 is the quantity before other limits. A target ₹520 gives gross 2.0 R:R. This is a simulation sizing example, not a security recommendation.

Actual fill policy:
- Signal on close of t: order is eligible no earlier than the next tradable session, unless a separate strategy proves prior placement before the event.
- Market-on-open candidate: use next open plus adverse slippage/fees, re-evaluate topology, limits and remaining reward under a *predeclared* gap policy. Do not fill at prior close.
- Buy stop trigger: if open gaps above trigger, simulate at open (plus slippage); otherwise a trigger hit within the bar may fill at trigger plus slippage under a deterministic model. Symmetric selling policy.
- Stop-loss gap: if open goes beyond stop, fill at the worse open plus adverse slippage, not the stale stop price. Daily bars cannot guarantee intrabar fill.
- Same bar stop and target both touched: use conservative adverse-first policy or mark ambiguous and report sensitivity. Never assume favorable ordering. Applies also to entry-plus-exit ambiguity.
- Model order expiration, max holding sessions, explicit exit rules, fees and taxes/charges applicable to the chosen simulated instrument, funding/borrow if modeling shorts, liquidity participation and partial/unfilled orders. Do not hardcode legal rates based on memory; verify current official/broker documentation if and when an execution model is defined.
- Store all costs in INR and as-of version. Compute gross and net results separately. No real order endpoint.

### 8.6 Qualification and explanation

Run geometry → context → plan feasibility → mandatory gates → virtual portfolio allocation. Persist every gate outcome, not only passes. An UNKNOWN mandatory input fails closed. Discretionary confirmatory indicators never bypass hard risk limits. Ranking among qualified candidates must be deterministic and versioned; resolve ties with a stable key rather than iteration order.

LLM input is structured, precomputed evidence and constraints. Output is explanatory text only. Example prompt policy: explain what candidate was recognized, why context/gates passed or failed, what the plan assumptions are, and what evidence remains missing. Cite feature/gate IDs. If the LLM is unavailable, deterministic decisions and reports still work. No tool permissions to modify market data, orders, paper ledger or strategy parameters.

### 8.7 CLI / operator workflow (PROPOSED)

Adapt command names to existing repository conventions. Suggested workflows:

```text
taa data sync --universe nifty100 --as-of YYYY-MM-DD
taa scan --universe nifty100 --as-of YYYY-MM-DD --strategy <id>
taa explain --symbol <symbol> --as-of YYYY-MM-DD --format json
taa backtest --start YYYY-MM-DD --end YYYY-MM-DD --config <versioned-config>
taa paper init --capital 500000
taa paper step --as-of YYYY-MM-DD
taa paper status
taa journal export --format csv
```

Report as-of date, data freshness, universe and strategy version, candidate count, qualified count, no-trade/rejection distribution, planned entry/stop/target/quantity, gross and net payoff, portfolio exposure and errors. Output machine-readable JSON/CSV as well as human-friendly tables. Keep the agent local-first; no automatic scheduling until manual run and idempotency are tested.

## 9. Backtesting and empirical validation requirements

Backtest results must represent a causal, event-driven simulation, not merely a retrospective chart labeling exercise.

### 9.1 Design

1. Pre-register a strategy hypothesis, parameter definitions, order/fill model, data range, exclusions, baseline, validation metrics and acceptance thresholds *before* looking at held-out results.
2. Obtain enough historical data to cover materially different market regimes; include all eligible point-in-time constituents, warm-up periods, untradeable days and historical corporate actions.
3. Use chronological train/development → validation → untouched final test periods. Use rolling/anchored walk-forward evaluation as appropriate. Avoid random time-series splits and label overlap leakage; purge/embargo near boundaries when required by forward holding horizons.
4. Use development periods to compare a small, justified candidate grid (e.g., swing windows, relative volume, zone tolerance). Do not optimize dozens of thresholds against the same test sample. Track all trials to make multiple-testing risk visible.
5. Use identical deterministic pattern, context, order and sizing logic in backtest and paper engine. Only the data/time source differs. The replay clock controls availability.
6. Simulate a joint portfolio: finite virtual cash, simultaneous positions, order priorities, costs and capital competition across symbols. Do not add independent per-stock results as though all trades can execute with the same capital.
7. Evaluate long and synthetic short separately, by strategy and market regime, with consistent assumptions.
8. Test robustness to adverse slippage, larger costs, gaps, different eligible fills, stop-target ordering, altered thresholds, symbol exclusions and data vendor differences.
9. Compare to meaningful baselines under comparable exposure/cost assumptions: Nifty 100 benchmark (prefer verified total-return series where appropriate), cash baseline, and a simple causal rule; report differences honestly.
10. Retain an untouched evaluation, and require a forward paper observation period. Proposed research checks do not become real-execution authorization.

### 9.2 Metrics — required reports

Let `p_i` be *net* realized trade P&L including costs, and `equity_t` marked-to-market portfolio equity.

| Metric | Definition / handling |
|---|---|
| Total trades | Count closed round-trip trade records; also report open/unfilled |
| Win rate | Count net profitable closed trades / closed trades |
| Average win/loss | Mean net gains / absolute mean net loss; handle zero counts |
| Expectancy/trade | mean(p_i), or p_win × avg_win − p_loss × avg_loss (break-even trades yield zero) |
| Realized R multiple | Net P&L / planned monetary risk at initial fill (record denominator convention) |
| Profit factor | sum positive p_i / abs(sum negative p_i); undefined with no losses, explicitly label |
| Portfolio return | ending equity / starting equity − 1 for no external flows |
| CAGR | (ending / starting)^(1/years) − 1, when valid |
| Drawdown | equity_t / running_peak_t − 1; most negative value is max drawdown (or reported positive magnitude, label it) |
| Sharpe | mean daily excess return / std daily excess return × sqrt(sessions/year); document risk-free series, annualization and small sample |
| Exposure/turnover | Capital/time exposure, net and gross directional exposure, notional turnover using declared conventions |
| Holding days | Trading sessions vs calendar days; label |
| Execution | Fill rate, orders rejected, gap losses, ambiguous-bar count, slippage and fee totals |
| Operational quality | Data missing/stale counts, latency, repeat-run consistency, failed gate reasons |

Also report sample size by period/strategy, equity curve, drawdown curve, trade log, distribution of R multiples, monthly/annual results, in-sample versus out-of-sample side by side, active config and assumptions. Use uncertainty intervals via suitable time-block resampling when enough data permit; avoid overconfident claims from a few trades.

Expected math example: gross payoff 2R with loss 1R breaks even at win probability 1/(1+2)=33.3% **before** costs and execution variation. That does not imply a 33.3% win rate is adequate for any actual strategy.

### 9.3 Validation status and promotion gates

- **Definition tested:** detectors and accounting match documented formulas.
- **Research candidate:** strategy is deterministic, causal and inspectable; no proven edge.
- **Empirically evaluated:** preregistered out-of-sample metrics and sensitivities are available, with all assumptions and failures.
- **Paper-only accepted:** user has reviewed evidence, drawdown, trade count, operational behavior and approved a forward simulation policy.
- **Live trading:** out of scope.

No numerical acceptance metrics for profitability, drawdown tolerance, minimum sample size or paper trial duration were approved in retrieved lessons. Codex should expose placeholders and request review rather than fabricate passing criteria. Never imply past returns will recur.

## 10. Implementation backlog and test checklist

### Phase 0 — Repository and contracts

- [ ] Inspect actual repo, existing tests and configs; summarize what already exists and resolve naming conflicts.
- [ ] Capture current behavior with fixture tests before modification.
- [ ] Create a versioned strategy registry with provenance, exact denominators, pending parameters and disabled unvalidated strategies.
- [ ] Confirm Nifty 100 point-in-time universe availability and starting virtual capital; flag missing data rather than masquerading as Nifty 100.

### Phase 1 — Data and Lesson 1–2 detectors

- [ ] Data validation, cache, session calendar, availability semantics, corporate actions and symbol mapping.
- [ ] Pure OHLCV features and pattern geometry.
- [ ] Separate context and qualification, with transparent reasons.
- [ ] Verify tests for bullish/bearish/neutral candles, candle anatomy identity, zero range, invalid high/low, zero volume, NaN, insufficient lookback, engulfing equality, wick-only overlap, hammer boundary, low-volume pattern.

### Phase 2 — Lesson 3 structure

- [ ] Causal 2+2 pivot detector, dual timestamps, strict tie policy and outside-bar handling.
- [ ] Trend states and protected levels; explicit BOS, CHoCH, range/false-break event lifecycles.
- [ ] As-of zones with cluster provenance and no future influence.
- [ ] Pullback detector and depth math; detect invalid legs and insufficient context.
- [ ] Test T+2 confirmation, HH/HL vs LH/LL, equality, range, unknown state, duplicate break suppression, late confirmations, gapped breaks, 40% and 41.2% retracement, break on wick versus close.

### Phase 3 — Qualification and portfolio

- [ ] Strategy-specific gates, entry/stop/target plan, risk and cost estimates, inclusive/exclusive boundary policy, NO_TRADE.
- [ ] Portfolio-wide sizing, open/pending risk, directional exposure and allocation; stable candidate ranking.
- [ ] Tests for rejected R:R=0.5, min R:R equality, long/short topology, zero stop distance, gaps, capped quantity, insufficient equity, costs, max open positions and rejection reasons.

### Phase 4 — Replay and paper ledger

- [ ] Event-driven simulation with next-event availability, order lifecycles, conservative ambiguous-bar policy and corporate-action treatment.
- [ ] Atomic ledger/cash/position accounting, mark-to-market, restart/idempotence and reconciliation.
- [ ] Required integration tests: no same-bar look-ahead fill; pivot unavailable before confirmation; append bars without changing historical as-of decisions; next-open gap through trigger or stop; both target and stop touched; suspended/missing bar; split; rejected order; repeated identical run; concurrent capital allocation; short execution assumptions clearly labeled.
- [ ] Validate deterministic replay matches paper engine on fixed fixture sessions.
- [ ] Backtest report, parameter registry, chronological validation and stress scenarios.

### Phase 5 — CLI + explainability + forward paper review

- [ ] Commands for sync, scan, explain, backtest, paper step, ledger/status/export.
- [ ] Audit every input, decision, gate, order and fill with as-of dates and versions.
- [ ] Optional input-constrained LLM explanation; test that disabling it changes no decisions.
- [ ] Forward paper-trading trial and user review. Never activate brokerage integrations.

### Definition of done for this handoff's implementable scope

- All formulas and geometry detectors have unit tests, including boundary and invalid inputs.
- Information availability is enforced by tests; no retroactive decisions.
- Backtest and paper logic share strategy and execution contracts.
- Portfolio accounting reconciles; costs, gaps and ambiguity are documented.
- Nifty 100 and ₹500,000 are configurable, with source and scope clarified.
- Candidate thresholds are configurable and marked experimental; no profit claims or hidden strategy activation.
- A reproducible report shows NO_TRADE and candidate rejection reasons, not only winning setups.
- Lessons 4–7 remain pending and their unreviewed rules are not added by stealth.

## 11. Pending learning topics and open decisions

### Lesson 4 — Technical indicators (RETRIEVED syllabus)

SMA/EMA, VWAP, MACD, RSI, ATR, relative volume. Focus on what each measures, mathematical definitions, warm-up/smoothing choices, appropriate timeframes and redundancy. On EOD data, session VWAP is not generally recoverable from one OHLCV candle; distinguish a daily-bar typical-price proxy from actual intraday volume-weighted calculation. Existing code can compute candidate features, but new strategy gates/sizing changes remain disabled until specification and assessment.

### Lessons 5–7 — PENDING; proposed sequence only

- Lesson 5: setup design, execution triggers, invalidation/targets and failure modes.
- Lesson 6: expectancy, position sizing, costs, portfolio risk, correlation and drawdown.
- Lesson 7: backtest engineering, overfit/leakage controls, evaluation and forward paper trading.

Confirm original lesson titles in the existing tutoring conversation before treating these as the canonical syllabus.

### Open decisions for Raja / Codex

- Which current repository and branch are authoritative? Is CLI-first replacing or complementing mobile/Streamlit?
- Which historical data source and point-in-time Nifty 100 membership series are available and authorized?
- What is the exact candidate strategy family and the approved prior trend, zone and trigger definition?
- Is short simulation synthetic only, or is a specific instrument and realistic carry/cost constraint intended?
- What execution schedule, holding limits, gap/cost policy and paper risk controls should be reviewed?
- What are the preregistered out-of-sample acceptance criteria and forward paper observation protocol?
- Can the original full user-pasted Ross Cameron transcript and exact Lesson 3 quiz be provided later?

## 12. Instructions to the receiving coding agent

Treat this as a design/learning handoff, not as authorization to deploy live trading or blindly implement every illustrative parameter.

1. Read repository instructions and existing tests.
2. Summarize current architecture and conflicts against this document, especially Nifty 50 versus Nifty 100 and any prior account-capital default.
3. Preserve working interfaces and strategy versions; avoid broad refactors.
4. Implement in small tested increments, beginning with data contracts, candle geometry, causal swing events and rejection transparency.
5. If a rule is underspecified, document a proposed parameterized convention and request review; do not quietly make it a validated rule.
6. Produce test evidence, a reproducible cost-aware research backtest, and a concise implementation handoff with unresolved assumptions.
7. Keep LLM explanation downstream and optional. No real-money execution.

**Final source caveat:** The original transcript is incomplete, exact historical quizzes are not fully accessible, and no empirical performance validation was retrieved. This file intentionally combines recovered curriculum with clearly distinguished new engineering specifications and illustrative experiments.
