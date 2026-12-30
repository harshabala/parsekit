<script lang="ts">
  import { fade, fly } from "svelte/transition";
  import { prefersReducedMotion } from "svelte/motion";
  import { t } from "../lib/i18n.svelte";
  import {
    hintFadeIn,
    hintFadeOut,
    MOTION_ENTER_MS,
    MOTION_ENTER_Y,
    easingDecelerate,
  } from "../lib/motion";
  import {
    approximateChatGptMessages,
    formatTokenCount,
    tokensSavedToday,
    type TokenStats,
  } from "../lib/tokenStats";
  import type { ConvertDestination } from "../lib/activation";
  import type { BatchTokenSavings } from "../lib/progress";

  let {
    batch,
    stats,
    successCount,
    failedCount,
    successRateLabel,
    showDestinationPrompt = false,
    onOpenOutput,
    onCopyLast,
    copyLastBusy = false,
    onConvertMore,
    onDestination,
  }: {
    batch: BatchTokenSavings;
    stats: TokenStats | null;
    successCount: number;
    failedCount: number;
    successRateLabel: string;
    showDestinationPrompt?: boolean;
    onOpenOutput: () => void;
    onCopyLast?: () => void;
    copyLastBusy?: boolean;
    onConvertMore: () => void;
    onDestination: (value: ConvertDestination) => void;
  } = $props();

  const reducedMotion = $derived(prefersReducedMotion.current);
  const hintFadeInParams = $derived(hintFadeIn(reducedMotion));
  const hintFadeOutParams = $derived(hintFadeOut(reducedMotion));
  const enterTransition = $derived(
    reducedMotion
      ? { y: 0, duration: 0 }
      : {
          y: MOTION_ENTER_Y,
          duration: MOTION_ENTER_MS,
          easing: easingDecelerate,
        },
  );

  let scope = $state<"batch" | "lifetime">("batch");
  let activeDayLabel = $state<string | null>(null);

  const batchTokens = $derived(batch.tokensSaved);
  const todayTokens = $derived(stats ? tokensSavedToday(stats) : 0);
  const lifetimeTokens = $derived(stats?.total_tokens_saved ?? 0);
  const lifetimeFiles = $derived(stats?.total_files_converted ?? 0);
  const chatApprox = $derived(approximateChatGptMessages(lifetimeTokens));
  const partialFail = $derived(failedCount > 0 && successCount > 0);
  const allFailed = $derived(failedCount > 0 && successCount === 0);
  const tone = $derived(
    allFailed ? "fail" : partialFail ? "warn" : "success",
  );

  const heroValue = $derived(
    scope === "batch"
      ? `+${t("scoreboard.tokensUnit", { count: formatTokenCount(batchTokens) })}`
      : t("scoreboard.tokensUnit", { count: formatTokenCount(lifetimeTokens) }),
  );

  // Build 48-day (12 x 4) activity heatmap from real stats.events timestamps.
  const HEATMAP_DAYS = 48;
  const heatmapCells = $derived.by(() => {
    const events = stats?.events ?? [];
    const buckets = new Map<string, { tokens: number; files: number }>();
    for (const ev of events) {
      const d = new Date(ev.ts);
      if (Number.isNaN(d.getTime())) continue;
      const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
      const prev = buckets.get(key) ?? { tokens: 0, files: 0 };
      buckets.set(key, {
        tokens: prev.tokens + Math.max(0, ev.tokens_saved),
        files: prev.files + 1,
      });
    }
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const cells: {
      key: string;
      label: string;
      tokens: number;
      files: number;
      level: 0 | 1 | 2 | 3 | 4;
    }[] = [];
    let maxTokens = 0;
    const raw: { key: string; date: Date; tokens: number; files: number }[] = [];
    for (let i = HEATMAP_DAYS - 1; i >= 0; i--) {
      const d = new Date(today);
      d.setDate(today.getDate() - i);
      const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
      const hit = buckets.get(key) ?? { tokens: 0, files: 0 };
      if (hit.tokens > maxTokens) maxTokens = hit.tokens;
      raw.push({ key, date: d, tokens: hit.tokens, files: hit.files });
    }
    for (const item of raw) {
      let level: 0 | 1 | 2 | 3 | 4 = 0;
      if (item.files > 0 && item.tokens === 0) {
        level = 1;
      } else if (item.tokens > 0 && maxTokens > 0) {
        const ratio = item.tokens / maxTokens;
        if (ratio >= 0.75) level = 4;
        else if (ratio >= 0.45) level = 3;
        else if (ratio >= 0.2) level = 2;
        else level = 1;
      }
      const dateText = item.date.toLocaleDateString(undefined, {
        month: "short",
        day: "numeric",
      });
      const label =
        item.files === 0
          ? t("scoreboard.heatmapDayEmpty", { date: dateText })
          : item.files === 1
            ? t("scoreboard.heatmapDayOne", {
                date: dateText,
                tokens: formatTokenCount(item.tokens),
              })
            : t("scoreboard.heatmapDayCount", {
                date: dateText,
                count: item.files,
                tokens: formatTokenCount(item.tokens),
              });
      cells.push({
        key: item.key,
        label,
        tokens: item.tokens,
        files: item.files,
        level,
      });
    }
    return cells;
  });

  const batchPagesUnlocked = $derived(batch.pagesUnlocked);
  const batchDocsUnlocked = $derived(batch.documentsUnlocked);
  const batchBaseline = $derived(batch.baselineTokens ?? 0);
  const batchOutput = $derived(batch.outputTokens ?? 0);
  const hasRealRatio = $derived(batchBaseline > 0 && batchTokens > 0);
  const strippedRatio = $derived(
    hasRealRatio ? Math.min(100, Math.max(0, Math.round((batchTokens / batchBaseline) * 100))) : 0,
  );
  const keptRatio = $derived(hasRealRatio ? Math.max(0, 100 - strippedRatio) : 100);
  const hasBatchDetail = $derived(
    batchTokens > 0 || batchPagesUnlocked > 0 || batchDocsUnlocked > 0,
  );
</script>

<section
  class="batch-scoreboard"
  class:tone-success={tone === "success"}
  class:tone-warn={tone === "warn"}
  class:tone-fail={tone === "fail"}
  aria-label={t("scoreboard.aria")}
  in:fly={enterTransition}
  out:fade={hintFadeOutParams}
>
  <!-- Scope switcher: This batch | All time -->
  <div class="scoreboard-top-row">
    <div class="scoreboard-scope-tabs" role="tablist" aria-label={t("scoreboard.aria")}>
      <span
        class="scoreboard-scope-thumb"
        class:is-lifetime={scope === "lifetime"}
        aria-hidden="true"
      ></span>
      <button
        type="button"
        role="tab"
        class="scoreboard-scope-tab"
        class:active={scope === "batch"}
        aria-selected={scope === "batch"}
        onclick={() => (scope = "batch")}
      >
        {t("scoreboard.scopeBatch")}
      </button>
      <button
        type="button"
        role="tab"
        class="scoreboard-scope-tab"
        class:active={scope === "lifetime"}
        aria-selected={scope === "lifetime"}
        onclick={() => (scope = "lifetime")}
      >
        {t("scoreboard.scopeAllTime")}
      </button>
    </div>
    <span class="scoreboard-status-tag">
      {#if allFailed}
        {t("scoreboard.titleFailed")}
      {:else if partialFail}
        {t("scoreboard.titlePartial")}
      {:else}
        {t("scoreboard.parsedCount", { count: successCount })}
      {/if}
    </span>
  </div>

  <!-- Hero metric -->
  <div class="scoreboard-hero-row">
    <span class="scoreboard-hero-value-stack" aria-live="polite">
      {#key scope}
        <span
          class="batch-scoreboard-hero-value"
          in:fade={hintFadeInParams}
          out:fade={hintFadeOutParams}
        >
          {heroValue}
        </span>
      {/key}
    </span>
    <span class="batch-scoreboard-hero-label">
      {scope === "batch" ? t("scoreboard.thisBatch") : t("scoreboard.allTime")}
    </span>
  </div>

  <!-- Data visualization: proportional Kept vs Stripped bar OR 48-day heatmap -->
  <div class="scoreboard-viz-stack">
    {#key scope}
      {#if scope === "batch"}
        <div
          class="scoreboard-viz-card"
          in:fade={hintFadeInParams}
          out:fade={hintFadeOutParams}
        >
          {#if hasRealRatio}
            <div class="scoreboard-ratio-bar" aria-hidden="true">
              <div class="scoreboard-ratio-kept" style="width: {keptRatio}%"></div>
              <div class="scoreboard-ratio-stripped" style="width: {strippedRatio}%"></div>
            </div>
          {/if}
          <div class="scoreboard-ratio-legend">
            <span class="scoreboard-legend-item">
              <span class="scoreboard-swatch scoreboard-swatch--kept"></span>
              {#if hasRealRatio}
                {formatTokenCount(batchOutput)} → {strippedRatio}%
              {:else if successCount === 1}
                {t("scoreboard.filesConvertedOne")}
              {:else}
                {t("scoreboard.filesConvertedCount", { count: successCount })}
              {/if}
            </span>
            <span class="scoreboard-legend-item scoreboard-legend-item--saved">
              <span class="scoreboard-swatch scoreboard-swatch--stripped"></span>
              {#if batchTokens > 0}
                {t("scoreboard.tokensSavedCount", { count: formatTokenCount(batchTokens) })}
              {:else if batchPagesUnlocked > 0}
                {batchPagesUnlocked === 1
                  ? t("scoreboard.ocrPagesOne")
                  : t("scoreboard.ocrPagesCount", {
                      count: formatTokenCount(batchPagesUnlocked),
                    })}
              {:else if hasBatchDetail}
                {batchDocsUnlocked === 1
                  ? t("scoreboard.scannedDocsOne")
                  : t("scoreboard.scannedDocsCount", {
                      count: formatTokenCount(batchDocsUnlocked),
                    })}
              {:else}
                {t("scoreboard.readyLocally")}
              {/if}
            </span>
          </div>
        </div>
      {:else}
        <div
          class="scoreboard-viz-card"
          in:fade={hintFadeInParams}
          out:fade={hintFadeOutParams}
        >
          <div
            class="scoreboard-heatmap"
            role="group"
            aria-label={t("scoreboard.heatmapAria")}
          >
            {#each heatmapCells as cell, i (cell.key)}
              <button
                type="button"
                class="heat-cell heat-level-{cell.level}"
                style="--i: {i}"
                aria-label={cell.label}
                title={cell.label}
                onmouseenter={() => (activeDayLabel = cell.label)}
                onfocus={() => (activeDayLabel = cell.label)}
                onclick={() => (activeDayLabel = cell.label)}
              ></button>
            {/each}
          </div>
          <div class="scoreboard-heat-footer">
            <span class="scoreboard-heat-readout">
              {#key activeDayLabel}
                <span
                  class="scoreboard-heat-readout-text"
                  in:fade={hintFadeInParams}
                  out:fade={hintFadeOutParams}
                >
                  {activeDayLabel ?? t("scoreboard.heatmapHover")}
                </span>
              {/key}
            </span>
            <span class="scoreboard-heat-scale" aria-hidden="true">
              <span class="heat-swatch heat-level-0"></span>
              <span class="heat-swatch heat-level-1"></span>
              <span class="heat-swatch heat-level-2"></span>
              <span class="heat-swatch heat-level-4"></span>
            </span>
          </div>
        </div>
      {/if}
    {/key}
  </div>

  <!-- 3-column hairline stat strip -->
  <dl class="batch-scoreboard-stats">
    <div class="batch-scoreboard-stat">
      <dt>{t("scoreboard.today")}</dt>
      <dd>{formatTokenCount(todayTokens)}</dd>
    </div>
    <div class="batch-scoreboard-stat">
      <dt>{t("scoreboard.allTime")}</dt>
      <dd>{formatTokenCount(lifetimeTokens)}</dd>
    </div>
    <div class="batch-scoreboard-stat">
      <dt>{t("scoreboard.filesAllTime")}</dt>
      <dd title={t("scoreboard.successRateHint")}>
        {formatTokenCount(lifetimeFiles)} · {successRateLabel}
      </dd>
    </div>
  </dl>

  {#if partialFail || allFailed}
    <p
      class="batch-scoreboard-fail-hint"
      role="status"
      in:fade={hintFadeInParams}
      out:fade={hintFadeOutParams}
    >
      {t("scoreboard.failHint", {
        ok: successCount,
        fail: failedCount,
      })}
    </p>
  {/if}

  <!-- Progressive disclosure: method + privacy -->
  <details class="batch-scoreboard-details">
    <summary>{t("scoreboard.aboutEstimate")}</summary>
    <p class="batch-scoreboard-method">{t("scoreboard.method")}</p>
    <p class="batch-scoreboard-privacy">{t("scoreboard.privacy")}</p>
    {#if lifetimeTokens > 0}
      <p class="batch-scoreboard-lifetime-note">
        {t("tokenSavings.chatGptApprox", { count: formatTokenCount(chatApprox) })}
        <span class="token-savings-approx-label">{t("tokenSavings.approximateLabel")}</span>
      </p>
    {/if}
  </details>
</section>

<!-- Destination Chips (progressively disclosed to keep post-convert calm) -->
{#if showDestinationPrompt && successCount > 0}
  <details
    class="batch-scoreboard-dest batch-scoreboard-details"
    in:fade={hintFadeInParams}
    out:fade={hintFadeOutParams}
  >
    <summary>{t("scoreboard.destTitle")}</summary>
    <div
      class="batch-scoreboard-dest-btns"
      role="group"
      aria-label={t("scoreboard.destAria")}
    >
      {#each [
        ["claude", "Claude"],
        ["chatgpt", "ChatGPT"],
        ["gemini", "Gemini"],
        ["obsidian", "Obsidian"],
      ] as [id, label]}
        <button
          type="button"
          class="batch-scoreboard-chip"
          onclick={() => onDestination(id as ConvertDestination)}
        >
          {label}
        </button>
      {/each}
      <button
        type="button"
        class="batch-scoreboard-chip"
        onclick={() => onDestination("other")}
      >
        {t("scoreboard.destOther")}
      </button>
      <button
        type="button"
        class="batch-scoreboard-chip batch-scoreboard-chip--quiet"
        onclick={() => onDestination("skipped")}
      >
        {t("scoreboard.destSkip")}
      </button>
    </div>
  </details>
{/if}

<!-- Primary & secondary actions -->
<div class="batch-scoreboard-actions">
  <button type="button" class="run-parse-btn" onclick={onOpenOutput}>
    {t("run.openOutput")}
  </button>
  {#if onCopyLast}
    <button
      type="button"
      class="secondary"
      disabled={copyLastBusy}
      aria-busy={copyLastBusy}
      onclick={onCopyLast}
    >
      {t("run.copyLast")}
    </button>
  {/if}
</div>
<button type="button" class="scoreboard-convert-more" onclick={onConvertMore}>
  {t("scoreboard.convertMore")}
</button>

<style>
  .batch-scoreboard {
    margin-top: 12px;
    padding: 12px;
    border-radius: 12px;
    border: 1px solid var(--border-color);
    background: var(--surface-elevated);
    box-shadow: none;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .batch-scoreboard.tone-success {
    border-color: color-mix(in srgb, var(--status-success) 35%, var(--border-color));
  }
  .batch-scoreboard.tone-warn {
    border-color: color-mix(in srgb, var(--status-warning) 40%, var(--border-color));
  }
  .batch-scoreboard.tone-fail {
    border-color: color-mix(in srgb, var(--status-error) 40%, var(--border-color));
  }

  .scoreboard-top-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .scoreboard-scope-tabs {
    position: relative;
    display: inline-grid;
    grid-template-columns: 1fr 1fr;
    padding: 2px;
    border-radius: 8px;
    background: var(--surface-container);
  }

  .scoreboard-scope-thumb {
    position: absolute;
    top: 2px;
    bottom: 2px;
    left: 2px;
    width: calc(50% - 2px);
    border-radius: 6px;
    background: var(--surface-elevated);
    box-shadow: 0 1px 2px var(--shadow-color);
    transition: transform 160ms var(--easing-decelerate);
    pointer-events: none;
  }

  .scoreboard-scope-thumb.is-lifetime {
    transform: translateX(100%);
  }

  .scoreboard-scope-tab {
    position: relative;
    z-index: 1;
    margin: 0;
    padding: 4px 10px;
    border: none;
    border-radius: 6px;
    background: transparent;
    color: var(--text-secondary);
    font-size: 11.5px;
    font-weight: 500;
    white-space: nowrap;
    cursor: pointer;
    box-shadow: none;
    transition: color 120ms var(--easing-standard);
  }

  .scoreboard-scope-tab.active {
    color: var(--text-primary);
  }

  .scoreboard-status-tag {
    font-size: 11px;
    font-weight: 500;
    color: var(--status-success);
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums;
  }
  .tone-warn .scoreboard-status-tag {
    color: var(--status-warning);
  }
  .tone-fail .scoreboard-status-tag {
    color: var(--status-error);
  }

  .scoreboard-hero-row {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
  }

  .scoreboard-hero-value-stack {
    display: inline-grid;
    align-items: baseline;
  }

  .batch-scoreboard-hero-value {
    grid-area: 1 / 1;
    font-size: 19px;
    font-weight: 600;
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums;
    letter-spacing: -0.025em;
    line-height: 1.2;
    color: var(--text-primary);
  }

  .batch-scoreboard-hero-label {
    font-size: 11px;
    color: var(--text-secondary);
  }

  .scoreboard-viz-stack {
    display: grid;
  }

  .scoreboard-viz-card {
    grid-area: 1 / 1;
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 8px;
    border-radius: 8px;
    background: var(--surface-container-low);
    border: 1px solid var(--border-subtle);
  }

  .scoreboard-ratio-bar {
    display: flex;
    height: 10px;
    width: 100%;
    border-radius: 999px;
    background: var(--border-subtle);
    overflow: hidden;
  }

  .scoreboard-ratio-kept {
    height: 100%;
    background: var(--accent-color);
    transform-origin: left center;
    animation: scoreboard-bar-scale 240ms var(--easing-decelerate) backwards;
  }

  .scoreboard-ratio-stripped {
    height: 100%;
    background: color-mix(in srgb, var(--status-success) 38%, transparent);
    transform-origin: left center;
    animation: scoreboard-bar-scale 240ms var(--easing-decelerate) backwards;
  }

  @keyframes scoreboard-bar-scale {
    from {
      transform: scaleX(0);
    }
    to {
      transform: scaleX(1);
    }
  }

  .scoreboard-ratio-legend {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums;
    font-size: 11px;
    color: var(--text-secondary);
  }

  .scoreboard-legend-item {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }

  .scoreboard-legend-item--saved {
    color: var(--status-success);
  }

  .scoreboard-swatch {
    width: 7px;
    height: 7px;
    border-radius: 2px;
  }

  .scoreboard-swatch--kept {
    background: var(--accent-color);
  }

  .scoreboard-swatch--stripped {
    background: color-mix(in srgb, var(--status-success) 65%, transparent);
  }

  .scoreboard-heatmap {
    display: grid;
    grid-template-columns: repeat(12, 1fr);
    gap: 3px;
  }

  .heat-cell {
    position: relative;
    min-width: 0;
    min-height: 0;
    height: 11px;
    width: 100%;
    padding: 0;
    margin: 0;
    border: none;
    border-radius: 2.5px;
    cursor: pointer;
    box-shadow: none;
    transition: transform 120ms var(--easing-decelerate), opacity 120ms var(--easing-decelerate);
    animation: scoreboard-heat-in 180ms var(--easing-decelerate) backwards;
    animation-delay: calc(min(var(--i), 48) * 4ms);
  }

  @keyframes scoreboard-heat-in {
    from {
      opacity: 0;
      transform: scale(0.85);
    }
    to {
      opacity: 1;
      transform: scale(1);
    }
  }

  .heat-cell:hover,
  .heat-cell:focus-visible {
    transform: scale(1.12);
    outline: 1.5px solid var(--accent-color);
    outline-offset: 1px;
    z-index: 1;
  }

  .heat-level-0 {
    background: var(--surface-container);
  }
  .heat-level-1 {
    background: color-mix(in srgb, var(--accent-color) 25%, transparent);
  }
  .heat-level-2 {
    background: color-mix(in srgb, var(--accent-color) 50%, transparent);
  }
  .heat-level-3 {
    background: color-mix(in srgb, var(--accent-color) 75%, transparent);
  }
  .heat-level-4 {
    background: var(--accent-color);
  }

  .scoreboard-heat-footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding-top: 2px;
  }

  .scoreboard-heat-readout {
    display: inline-grid;
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums;
    font-size: 11px;
    color: var(--text-secondary);
  }

  .scoreboard-heat-readout-text {
    grid-area: 1 / 1;
  }

  .scoreboard-heat-scale {
    display: inline-flex;
    align-items: center;
    gap: 2px;
  }

  .heat-swatch {
    width: 7px;
    height: 7px;
    border-radius: 2px;
    display: inline-block;
  }

  .batch-scoreboard-stats {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    margin: 0;
    padding-top: 8px;
    border-top: 1px solid var(--border-subtle);
    text-align: center;
  }

  .batch-scoreboard-stat {
    padding: 0 4px;
    border-right: 1px solid var(--border-subtle);
  }
  .batch-scoreboard-stat:last-child {
    border-right: none;
  }

  .batch-scoreboard-stats dt {
    font-size: 11px;
    color: var(--text-secondary);
    margin: 0;
  }

  .batch-scoreboard-stats dd {
    margin: 2px 0 0;
    font-size: 11px;
    font-weight: 500;
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums;
    color: var(--text-primary);
  }

  .batch-scoreboard-fail-hint {
    margin: 0;
    padding: 8px 10px;
    border-radius: 8px;
    font-size: 11.5px;
    line-height: 1.4;
    color: var(--on-warning-container);
    background: var(--warning-container);
  }
  .tone-fail .batch-scoreboard-fail-hint {
    color: var(--on-error-container);
    background: var(--error-container);
  }

  .batch-scoreboard-actions {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px;
    margin-top: 10px;
  }

  .scoreboard-convert-more {
    width: 100%;
    margin-top: 4px;
    padding: 6px;
    border: none;
    background: transparent;
    color: var(--link-color);
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    box-shadow: none;
  }
  .scoreboard-convert-more:hover {
    text-decoration: underline;
    text-underline-offset: 2px;
  }

  .batch-scoreboard-dest {
    margin-top: 10px;
  }
  .batch-scoreboard-dest-title {
    margin: 0 0 6px;
    font-size: 11px;
    font-weight: 500;
    color: var(--text-secondary);
  }
  .batch-scoreboard-dest-btns {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }
  .batch-scoreboard-chip {
    margin: 0;
    padding: 4px 10px;
    min-height: 28px;
    border-radius: 999px;
    border: 1px solid var(--border-color);
    background: var(--surface-elevated);
    color: var(--text-primary);
    font-size: 11.5px;
    font-weight: 500;
    cursor: pointer;
    transition:
      transform 100ms var(--easing-decelerate),
      background-color 120ms var(--easing-decelerate);
  }
  .batch-scoreboard-chip:hover {
    background: var(--surface-container);
  }
  .batch-scoreboard-chip:focus-visible {
    outline: 2px solid var(--focus-ring);
    outline-offset: 2px;
  }
  .batch-scoreboard-chip:active {
    transform: scale(0.97);
  }
  .batch-scoreboard-chip--quiet {
    background: transparent;
    border-color: var(--border-subtle);
    color: var(--text-secondary);
  }

  .batch-scoreboard-details {
    font-size: 11px;
    line-height: 1.4;
    color: var(--text-secondary);
  }
  .batch-scoreboard-details summary {
    cursor: pointer;
    font-weight: 500;
    color: var(--link-color);
    list-style: none;
    user-select: none;
  }
  .batch-scoreboard-details summary::-webkit-details-marker {
    display: none;
  }
  .batch-scoreboard-details summary::before {
    content: "› ";
    display: inline-block;
    transition: transform 120ms var(--easing-decelerate);
  }
  .batch-scoreboard-details[open] summary::before {
    transform: rotate(90deg);
  }
  .batch-scoreboard-details[open] > :not(summary) {
    animation: scoreboard-detail-reveal 160ms var(--easing-decelerate) backwards;
  }
  @keyframes scoreboard-detail-reveal {
    from {
      opacity: 0;
      transform: translateY(4px);
    }
    to {
      opacity: 1;
      transform: translateY(0);
    }
  }
  .batch-scoreboard-method,
  .batch-scoreboard-privacy,
  .batch-scoreboard-lifetime-note {
    margin: 6px 0 0;
  }

  @media (prefers-reduced-motion: reduce) {
    .scoreboard-scope-thumb,
    .scoreboard-scope-tab,
    .heat-cell,
    .batch-scoreboard-chip,
    .batch-scoreboard-details summary::before {
      transition: none;
    }

    .scoreboard-ratio-kept,
    .scoreboard-ratio-stripped,
    .heat-cell,
    .batch-scoreboard-details[open] > :not(summary) {
      animation: none;
    }
  }
</style>
