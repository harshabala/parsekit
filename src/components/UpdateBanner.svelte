<script lang="ts">
  import { fade } from "svelte/transition";
  import { prefersReducedMotion } from "svelte/motion";
  import ArrowCircleUpIcon from "phosphor-svelte/lib/ArrowCircleUpIcon";
  import { t } from "../lib/i18n.svelte";
  import type { UpdateInfo } from "../lib/update";
  import { hintFadeIn, hintFadeOut } from "../lib/motion";

  const reducedMotion = $derived(prefersReducedMotion.current);
  const hintFadeInParams = $derived(hintFadeIn(reducedMotion));
  const hintFadeOutParams = $derived(hintFadeOut(reducedMotion));

  let {
    info,
    installing = false,
    error = null,
    onInstall,
    onDismiss,
  }: {
    info: UpdateInfo;
    installing?: boolean;
    error?: string | null;
    onInstall: () => void;
    onDismiss: () => void;
  } = $props();

  const versionLabel = $derived(info.version ?? "?");
</script>

<div
  class="update-banner"
  role="status"
  aria-live="polite"
  aria-label={t("update.bannerAria", { version: versionLabel })}
>
  <div class="update-banner-header">
    <div class="update-banner-lead">
      <ArrowCircleUpIcon size={16} weight="regular" aria-hidden="true" />
      <p class="update-banner-text">
        {t("update.available", { version: versionLabel })}
      </p>
    </div>
    {#if info.version}
      <span class="update-banner-version">v{versionLabel}</span>
    {/if}
  </div>
  <div class="update-banner-actions">
    <button
      type="button"
      class="update-banner-primary"
      disabled={installing}
      aria-busy={installing}
      onclick={onInstall}
    >
      {#key installing}
        <span in:fade={hintFadeInParams} out:fade={hintFadeOutParams}>
          {installing ? t("update.installing") : t("update.installRestart")}
        </span>
      {/key}
    </button>
    <button
      type="button"
      class="update-banner-secondary"
      disabled={installing}
      onclick={onDismiss}
    >
      {t("update.later")}
    </button>
  </div>
  {#if error}
    <p class="update-banner-error" in:fade={hintFadeInParams} out:fade={hintFadeOutParams}>
      {error}
    </p>
  {/if}
</div>