"""Live scoreboard page (live.html), added Dec 18, 2026 at Ron's ask.

The page is static HTML with browser JavaScript: it fetches ESPN's
public scoreboard endpoint directly every 30 seconds while the tab
is visible (the endpoint sends Access-Control-Allow-Origin: *, and
it is the same endpoint fetch_games.py and predict.py already use),
so scores stay current with no backend and no extra Actions runs.

Model numbers come from the predictions CSVs served by the site
itself. The intraday workflows only commit predictions.html, so
live.html cannot rely on being regenerated when lines move; instead
the browser fetches data/predictions_YYYY_MM_DD.csv for yesterday,
today, and tomorrow (Chicago dates, the file is named for the day
predict.py generated it and holds the next three days of games),
keeps the latest snapshot per game, and overlays it on the ESPN
slate by team name. A build-time snapshot of the same payload is
embedded as a fallback if those fetches fail.

This module is separate from build_page.py on purpose: importing
build_page reads the whole games history and takes half a minute,
while these helpers are pure and unit-testable (test_live_page.py).
No model formula lives here, only display arithmetic.
"""

import csv
import html
import json
import re
import unicodedata
from pathlib import Path

ESPN_SCOREBOARD = (
    "https://site.api.espn.com/apis/site/v2/sports/basketball/"
    "mens-college-basketball/scoreboard")
REFRESH_MS = 30000


def norm_name(name):
    """Team name -> matching key: lowercase ASCII words only."""
    s = unicodedata.normalize("NFKD", name or "")
    s = s.encode("ascii", "ignore").decode("ascii").lower()
    s = s.replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def latest_snapshot_rows(rows):
    """One row per game: the latest snapshot row for it.

    Same rule as build_page._latest_snapshot_rows, duplicated so
    this module stays importable without the games history.
    """
    best = {}
    for i, r in enumerate(rows):
        key = (r.get("date", ""), r.get("home", ""),
               r.get("away", ""))
        rank = (r.get("snapshot_at") or "", i)
        if key not in best or rank > best[key][0]:
            best[key] = (rank, i, r)
    return [r for _, _, r in sorted(best.values(),
                                     key=lambda t: t[1])]


def payload_from_rows(rows):
    """Predictions CSV rows -> the compact overlay payload.

    Only the fields the Live page shows. margin is the model
    margin for the home team (positive means home favored);
    market_spread is the saved home-team line (negative means
    home favored), matching predict.py's convention.
    """
    games = []
    for r in latest_snapshot_rows(rows):
        games.append({
            "date": r.get("date", ""),
            "tipoff": r.get("tipoff", ""),
            "home": r.get("home", ""),
            "away": r.get("away", ""),
            "home_short": r.get("home_short") or r.get("home", ""),
            "away_short": r.get("away_short") or r.get("away", ""),
            "neutral": str(r.get("neutral_site", "")).lower()
                       in ("true", "1", "yes"),
            "margin": _float(r.get("margin")),
            "total": _float(r.get("total")),
            "home_pts": _float(r.get("home_pts")),
            "away_pts": _float(r.get("away_pts")),
            "market_spread": _float(r.get("market_spread")),
            "market_total": _float(r.get("market_total")),
            "snapshot_at": r.get("snapshot_at", ""),
        })
    return games


def payload_from_csv(path):
    """Overlay payload from a predictions CSV path, [] if absent."""
    if path is None or not Path(path).exists():
        return []
    with open(path, newline="") as f:
        return payload_from_rows(list(csv.DictReader(f)))


def match_prediction(games, home_name, away_name, date=""):
    """Find the prediction for an ESPN game, or None.

    Exact normalized home/away match first, then the swapped
    orientation (neutral-site listings sometimes flip home and
    away). Returns (game, swapped). A same-date game beats a
    different-date rematch between the same teams.
    """
    home_key, away_key = norm_name(home_name), norm_name(away_name)
    best = None
    for g in games:
        gh, ga = norm_name(g.get("home")), norm_name(g.get("away"))
        if (gh, ga) == (home_key, away_key):
            swapped = False
        elif (gh, ga) == (away_key, home_key):
            swapped = True
        else:
            continue
        score = (0 if date and g.get("date") == date else 1,
                 1 if swapped else 0)
        if best is None or score < best[0]:
            best = (score, g, swapped)
    if best is None:
        return None
    return best[1], best[2]


def plain_spread(home_short, away_short, margin):
    """Model margin (home positive) in plain words.

    "Nevada by 5.0", never a bare signed number. A margin that
    rounds to zero is a pick'em.
    """
    if margin is None:
        return ""
    if abs(margin) < 0.05:
        return "Pick'em"
    team = home_short if margin > 0 else away_short
    return f"{team} by {abs(margin):.1f}"


def plain_line(home_short, away_short, home_line):
    """Market home-team line (home favorite negative) in words."""
    if home_line is None:
        return ""
    if abs(home_line) < 0.05:
        return "Pick'em"
    team = home_short if home_line < 0 else away_short
    return f"{team} by {abs(home_line):.1f}"


def cover_text(margin, home_line, home_score, away_score,
               final=False):
    """Live cover status for our pick, plain arithmetic only.

    margin is the model margin for the home team, home_line the
    market home-team line. Returns "" when there is no line to
    judge against. No grade, no confidence call: just where the
    current score sits against the line right now.
    """
    if margin is None or home_line is None:
        return ""
    current = home_score - away_score
    home_cover_by = current + home_line
    pick_by = home_cover_by if margin >= 0 else -home_cover_by
    if abs(pick_by) < 0.05:
        return ("Our pick finished exactly on the line" if final
                else "Our pick is exactly on the line right now")
    if pick_by > 0:
        return (f"Our pick covered by {pick_by:.1f}" if final
                else f"Our pick is covering by {pick_by:.1f} "
                     "right now")
    return (f"Our pick missed covering by {abs(pick_by):.1f}"
            if final
            else f"Our pick is {abs(pick_by):.1f} points short "
                 "of covering right now")


LIVE_CSS = """
.live-controls { display: flex; flex-wrap: wrap; gap: 8px;
  align-items: center; margin: 14px 0; }
.live-controls button { background: #11161d; color: #e8ecf1;
  border: 1px solid #232b36; border-radius: 999px;
  padding: 7px 14px; font-weight: 600; font-size: 14px;
  cursor: pointer; }
.live-controls button.active { background: #0f2a1a;
  border-color: #7ee787; color: #7ee787; }
.live-controls input { background: #11161d; color: #e8ecf1;
  border: 1px solid #232b36; border-radius: 999px;
  padding: 7px 14px; font-size: 14px; min-width: 180px; }
.live-meta { color: #9aa7b4; font-size: 14px; margin: 6px 0; }
.live-error { border: 1px solid #e3b341; background: #2a2113;
  color: #ffd479; border-radius: 8px; padding: 10px 12px;
  margin: 10px 0; }
.live-grid { display: grid; gap: 12px;
  grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); }
.live-card { background: #11161d; border: 1px solid #232b36;
  border-radius: 10px; padding: 12px 14px; }
.live-card.is-live { border-color: #7ee787; }
.live-status { display: flex; justify-content: space-between;
  gap: 8px; font-size: 12px; font-weight: 700;
  text-transform: uppercase; letter-spacing: .04em;
  color: #9aa7b4; margin-bottom: 8px; }
.live-status .now { color: #7ee787; }
.live-team { display: flex; align-items: center; gap: 8px;
  padding: 3px 0; }
.live-team img { width: 24px; height: 24px; object-fit: contain; }
.live-team .name { flex: 1; font-weight: 600; }
.live-team .score { font-size: 20px; font-weight: 700;
  font-variant-numeric: tabular-nums; }
.live-team.winner .name, .live-team.winner .score { color: #7ee787; }
.live-venue { color: #9aa7b4; font-size: 12px; margin-top: 6px; }
.live-model { border-top: 1px solid #232b36; margin-top: 10px;
  padding-top: 8px; font-size: 14px; }
.live-model p { margin: 3px 0; }
.live-model .label { color: #9aa7b4; }
.live-cover { font-weight: 700; }
"""

# Browser code. Plain string, no f-string: the braces are JS.
LIVE_JS = r"""
(function () {
  "use strict";
  var ESPN = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard";
  var REFRESH_MS = 30000;
  var embedded = (typeof LIVE_EMBEDDED !== "undefined")
    ? LIVE_EMBEDDED : {games: []};
  var state = {filter: "all", search: "", events: [],
               games: embedded.games || [], updated: null,
               error: "", cycles: 0};

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function norm(s) {
    return String(s || "").toLowerCase().replace(/&/g, " and ")
      .replace(/[^a-z0-9]+/g, " ").trim();
  }
  function chicagoDate(offsetDays) {
    var d = new Date(Date.now() + (offsetDays || 0) * 86400000);
    var parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "America/Chicago", year: "numeric",
      month: "2-digit", day: "2-digit"}).formatToParts(d);
    var m = {};
    parts.forEach(function (p) { m[p.type] = p.value; });
    return {ymd: m.year + m.month + m.day,
            file: m.year + "_" + m.month + "_" + m.day};
  }
  function fmtTimeCT(iso) {
    var d = new Date(iso);
    if (isNaN(d)) return "";
    return new Intl.DateTimeFormat("en-US", {
      timeZone: "America/Chicago", hour: "numeric",
      minute: "2-digit"}).format(d) + " CT";
  }
  function parseCSV(text) {
    var rows = [], row = [], field = "", quoted = false;
    for (var i = 0; i < text.length; i++) {
      var c = text[i];
      if (quoted) {
        if (c === '"') {
          if (text[i + 1] === '"') { field += '"'; i++; }
          else quoted = false;
        } else field += c;
      } else if (c === '"') quoted = true;
      else if (c === ",") { row.push(field); field = ""; }
      else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i++;
        row.push(field); field = "";
        if (row.length > 1 || row[0] !== "") rows.push(row);
        row = [];
      } else field += c;
    }
    if (field !== "" || row.length) { row.push(field); rows.push(row); }
    if (!rows.length) return [];
    var head = rows[0];
    return rows.slice(1).map(function (r) {
      var o = {};
      head.forEach(function (h, j) { o[h] = r[j] || ""; });
      return o;
    });
  }
  function num(v) {
    var n = parseFloat(v);
    return isNaN(n) ? null : n;
  }
  function rowToGame(r) {
    return {date: r.date || "", tipoff: r.tipoff || "",
      home: r.home || "", away: r.away || "",
      home_short: r.home_short || r.home || "",
      away_short: r.away_short || r.away || "",
      neutral: String(r.neutral_site).toLowerCase() === "true",
      margin: num(r.margin), total: num(r.total),
      home_pts: num(r.home_pts), away_pts: num(r.away_pts),
      market_spread: num(r.market_spread),
      market_total: num(r.market_total),
      snapshot_at: r.snapshot_at || ""};
  }
  function mergeGames(lists) {
    var best = {};
    lists.forEach(function (games) {
      games.forEach(function (g) {
        var key = g.date + "|" + norm(g.home) + "|" + norm(g.away);
        if (!best[key] ||
            (g.snapshot_at || "") >= (best[key].snapshot_at || "")) {
          best[key] = g;
        }
      });
    });
    return Object.keys(best).map(function (k) { return best[k]; });
  }
  function fetchPredictions() {
    var bucket = Math.floor(Date.now() / 300000);
    var jobs = [-1, 0, 1].map(function (off) {
      var url = "data/predictions_" + chicagoDate(off).file +
        ".csv?v=" + bucket;
      return fetch(url).then(function (r) {
        if (!r.ok) throw new Error("csv " + r.status);
        return r.text();
      }).then(function (t) {
        return parseCSV(t).map(rowToGame);
      }).catch(function () { return null; });
    });
    return Promise.all(jobs).then(function (lists) {
      var got = lists.filter(function (x) { return x !== null; });
      if (got.length) {
        state.games = mergeGames([embedded.games || []].concat(got));
      }
    });
  }
  function matchGame(homeName, awayName, dateYmd) {
    var hk = norm(homeName), ak = norm(awayName), best = null;
    state.games.forEach(function (g) {
      var gh = norm(g.home), ga = norm(g.away), swapped;
      if (gh === hk && ga === ak) swapped = false;
      else if (gh === ak && ga === hk) swapped = true;
      else return;
      var score = (g.date === dateYmd ? 0 : 2) + (swapped ? 1 : 0);
      if (!best || score < best.score) {
        best = {game: g, swapped: swapped, score: score};
      }
    });
    return best;
  }
  function plainSpread(homeShort, awayShort, margin) {
    if (margin == null) return "";
    if (Math.abs(margin) < 0.05) return "Pick'em";
    return (margin > 0 ? homeShort : awayShort) + " by " +
      Math.abs(margin).toFixed(1);
  }
  function plainLine(homeShort, awayShort, homeLine) {
    if (homeLine == null) return "";
    if (Math.abs(homeLine) < 0.05) return "Pick'em";
    return (homeLine < 0 ? homeShort : awayShort) + " by " +
      Math.abs(homeLine).toFixed(1);
  }
  function coverText(margin, homeLine, homeScore, awayScore, final) {
    if (margin == null || homeLine == null) return "";
    var homeBy = (homeScore - awayScore) + homeLine;
    var pickBy = margin >= 0 ? homeBy : -homeBy;
    if (Math.abs(pickBy) < 0.05) {
      return final ? "Our pick finished exactly on the line"
        : "Our pick is exactly on the line right now";
    }
    if (pickBy > 0) {
      return final ? "Our pick covered by " + pickBy.toFixed(1)
        : "Our pick is covering by " + pickBy.toFixed(1) +
          " right now";
    }
    return final
      ? "Our pick missed covering by " + Math.abs(pickBy).toFixed(1)
      : "Our pick is " + Math.abs(pickBy).toFixed(1) +
        " points short of covering right now";
  }
  function teamRow(comp, stateName, winner) {
    var team = comp.team || {};
    var name = team.shortDisplayName || team.displayName || "";
    var logo = (team.logo && team.logo.indexOf("https://") === 0)
      ? '<img src="' + esc(team.logo) + '" alt="">' : "";
    var score = stateName === "pre" ? "" : esc(comp.score || "0");
    return '<div class="live-team' + (winner ? " winner" : "") +
      '">' + logo + '<span class="name">' + esc(name) +
      '</span><span class="score">' + score + "</span></div>";
  }
  function card(ev, dateYmd) {
    var comp = (ev.competitions || [])[0] || {};
    var status = comp.status || {};
    var type = status.type || {};
    var stateName = type.state || "pre";
    var home = null, away = null;
    (comp.competitors || []).forEach(function (c) {
      if (c.homeAway === "home") home = c; else away = c;
    });
    if (!home || !away) return "";
    var homeScore = parseInt(home.score, 10) || 0;
    var awayScore = parseInt(away.score, 10) || 0;
    var networks = [];
    (comp.broadcasts || []).forEach(function (b) {
      (b.names || []).forEach(function (n) { networks.push(n); });
    });
    var statusText;
    if (stateName === "post") statusText = "Final";
    else if (stateName === "in") {
      statusText = type.shortDetail || type.detail || "Live";
    } else statusText = fmtTimeCT(ev.date);
    var m = matchGame(home.team.displayName,
                      away.team.displayName, dateYmd);
    var modelHtml = "";
    if (m) {
      var g = m.game, s = m.swapped ? -1 : 1;
      var homeShort = m.swapped ? g.away_short : g.home_short;
      var awayShort = m.swapped ? g.home_short : g.away_short;
      var margin = g.margin == null ? null : s * g.margin;
      var homePts = m.swapped ? g.away_pts : g.home_pts;
      var awayPts = m.swapped ? g.home_pts : g.away_pts;
      var odds = (comp.odds || [])[0] || {};
      var dkLine = num(odds.spread);
      var dkTotal = num(odds.overUnder);
      var savedLine = g.market_spread == null
        ? null : s * g.market_spread;
      var line = dkLine != null ? dkLine : savedLine;
      var marketTotal = dkTotal != null ? dkTotal : g.market_total;
      var lineLabel = dkLine != null
        ? "DraftKings now" : "Saved line";
      var lines = [];
      var modelLine = plainSpread(homeShort, awayShort, margin);
      if (modelLine) {
        var pred = (homePts != null && awayPts != null)
          ? " · predicted " + Math.round(awayPts) + "-" +
            Math.round(homePts)
          : "";
        lines.push('<p><span class="label">Model:</span> ' +
          esc(modelLine) + esc(pred) + "</p>");
      }
      if (line != null) {
        lines.push('<p><span class="label">' + lineLabel +
          ":</span> " +
          esc(plainLine(homeShort, awayShort, line)) + "</p>");
      }
      if (g.total != null) {
        var tot = '<p><span class="label">Totals:</span> model ' +
          g.total.toFixed(1);
        if (marketTotal != null) {
          tot += " vs market " + marketTotal.toFixed(1);
        }
        lines.push(tot + "</p>");
      }
      if (stateName !== "pre") {
        var cover = coverText(margin, line, homeScore, awayScore,
                              stateName === "post");
        if (cover) {
          lines.push('<p class="live-cover">' + esc(cover) + "</p>");
        }
      }
      if (lines.length) {
        modelHtml = '<div class="live-model">' +
          lines.join("") + "</div>";
      }
    }
    var venue = (comp.venue || {}).fullName || "";
    var neutral = comp.neutralSite ? " · neutral site" : "";
    var awayWinner = stateName === "post" && awayScore > homeScore;
    var homeWinner = stateName === "post" && homeScore > awayScore;
    return '<article class="live-card' +
      (stateName === "in" ? " is-live" : "") + '">' +
      '<div class="live-status"><span class="' +
      (stateName === "in" ? "now" : "") + '">' +
      esc(statusText) + "</span><span>" +
      esc(networks.join(", ")) + "</span></div>" +
      teamRow(away, stateName, awayWinner) +
      teamRow(home, stateName, homeWinner) +
      (venue ? '<div class="live-venue">' + esc(venue) +
        esc(neutral) + "</div>" : "") +
      modelHtml + "</article>";
  }
  function stateOf(ev) {
    var comp = (ev.competitions || [])[0] || {};
    return ((comp.status || {}).type || {}).state || "pre";
  }
  function render() {
    var dateYmd = chicagoDate(0).ymd;
    var order = {in: 0, pre: 1, post: 2};
    var counts = {in: 0, pre: 0, post: 0};
    state.events.forEach(function (ev) { counts[stateOf(ev)]++; });
    var q = norm(state.search);
    var shown = state.events.filter(function (ev) {
      var st = stateOf(ev);
      if (state.filter === "live" && st !== "in") return false;
      if (state.filter === "upcoming" && st !== "pre") return false;
      if (state.filter === "final" && st !== "post") return false;
      if (q) {
        var comp = (ev.competitions || [])[0] || {};
        var hay = norm(ev.name || "");
        (comp.broadcasts || []).forEach(function (b) {
          hay += " " + norm((b.names || []).join(" "));
        });
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    }).sort(function (a, b) {
      var d = order[stateOf(a)] - order[stateOf(b)];
      if (d) return d;
      return String(a.date) < String(b.date) ? -1 : 1;
    });
    document.getElementById("live-counts").textContent =
      counts.in + " live · " + counts.pre + " upcoming · " +
      counts.post + " final · " + state.events.length + " games";
    var stamp = document.getElementById("live-updated");
    if (state.updated) {
      stamp.textContent = "Scores updated " +
        fmtTimeCT(state.updated.toISOString()) +
        ". Checks every 30 seconds while this tab is visible.";
    }
    var err = document.getElementById("live-error");
    if (state.error) {
      err.textContent = state.error;
      err.style.display = "block";
    } else err.style.display = "none";
    document.getElementById("live-grid").innerHTML = shown.length
      ? shown.map(function (ev) { return card(ev, dateYmd); }).join("")
      : '<p class="live-meta">No games match.</p>';
  }
  function refresh() {
    if (document.hidden) return;
    state.cycles++;
    var jobs = [];
    if (state.cycles === 1 || state.cycles % 10 === 0) {
      jobs.push(fetchPredictions());
    }
    var url = ESPN + "?dates=" + chicagoDate(0).ymd +
      "&limit=500&groups=50";
    jobs.push(fetch(url).then(function (r) {
      if (!r.ok) throw new Error("espn " + r.status);
      return r.json();
    }).then(function (d) {
      state.events = d.events || [];
      state.updated = new Date();
      state.error = "";
    }).catch(function () {
      state.error = state.events.length
        ? "Could not refresh scores from ESPN. Showing the last " +
          "scores that loaded."
        : "Could not load scores from ESPN right now. " +
          "This page will keep trying every 30 seconds.";
    }));
    Promise.all(jobs).then(render);
  }
  document.querySelectorAll("[data-live-filter]").forEach(
    function (btn) {
      btn.addEventListener("click", function () {
        state.filter = btn.getAttribute("data-live-filter");
        document.querySelectorAll("[data-live-filter]").forEach(
          function (b) {
            b.classList.toggle("active", b === btn);
          });
        render();
      });
    });
  document.getElementById("live-search").addEventListener(
    "input", function (e) {
      state.search = e.target.value;
      render();
    });
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) refresh();
  });
  refresh();
  setInterval(refresh, REFRESH_MS);
})();
"""


def live_section_html(payload):
    """Body section for live.html, with the fallback payload."""
    embedded = json.dumps({"games": payload},
                          separators=(",", ":"))
    # A team name can never contain this, but keep the script
    # tag unbreakable on principle.
    embedded = embedded.replace("</", "<\\/")
    return f"""<section id="live">
<h2>Live scoreboard</h2>
<p class="lede">Today's games from ESPN, checked every 30 seconds
while this tab is visible, with our model spread and total next to
the current DraftKings line where we have a prediction. Cover
status during a game is plain arithmetic, current score against
the line right now, not a new prediction.</p>
<div class="live-controls">
<button type="button" data-live-filter="all" class="active">All</button>
<button type="button" data-live-filter="live">Live</button>
<button type="button" data-live-filter="upcoming">Upcoming</button>
<button type="button" data-live-filter="final">Final</button>
<input id="live-search" type="search" placeholder="Team or network"
 aria-label="Search team or network">
</div>
<p class="live-meta" id="live-counts">Loading games...</p>
<p class="live-meta" id="live-updated"></p>
<div class="live-error" id="live-error" style="display:none"></div>
<div class="live-grid" id="live-grid"></div>
<p class="note">Scores, clock, network, venue, and the current
DraftKings line come from ESPN's public scoreboard. If ESPN drops
the line after tip, the card falls back to the line saved in our
latest predictions snapshot and says so. Games against non-D1
teams show the score only, since we do not rate them. Model
numbers refresh from the predictions file on this site, so they
move when a market-line grab lands, not with every score check.</p>
</section>
<script>var LIVE_EMBEDDED = {embedded};</script>
<script>{LIVE_JS}</script>"""


def write_live_page(here, nav_html, css, datestamp, built,
                    site_description, repo, predictions_csv):
    """Write live.html next to the other split pages."""
    here = Path(here)
    payload = payload_from_csv(predictions_csv)
    body = (f"<h1>College Ratings</h1>\n"
            f'<p class="datestamp">{html.escape(datestamp)}</p>\n'
            f"{nav_html}" + live_section_html(payload))
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Live | College Ratings</title>
<meta name="description" content="{html.escape(site_description)}">
<style>{css}{LIVE_CSS}</style>
</head>
<body>
{body}
<footer>
<p>Data: ESPN public scoreboard and box scores. Code and full CSVs:
<a href="{repo}">RD3-LIL/RonPom on GitHub</a>. Built {built}.
Torvik ratings from barttorvik.com. Not affiliated with KenPom or Bart Torvik.</p>
</footer>
</body>
</html>
"""
    out = here / "live.html"
    out.write_text(doc)
    print(f"Wrote {out}: {len(doc)} bytes, "
          f"{len(payload)} embedded predictions")
    return len(doc)
