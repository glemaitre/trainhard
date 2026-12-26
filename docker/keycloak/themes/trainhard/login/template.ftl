<#import "theme-resources.ftl" as themeResourceTags>
<#macro username>
  <#assign label>
    <#if !realm.loginWithEmailAllowed>${msg("username")}<#elseif !realm.registrationEmailAsUsername>${msg("usernameOrEmail")}<#else>${msg("email")}</#if>
  </#assign>
  <div class="pf-v5-c-form__group">
    <div class="pf-v5-c-form__group-label">
      <label for="kc-attempted-username" class="pf-v5-c-form__label">
        <span class="pf-v5-c-form__label-text">${label}</span>
      </label>
    </div>
    <div class="pf-v5-c-input-group">
      <div class="pf-v5-c-input-group__item pf-m-fill">
        <span class="pf-v5-c-form-control pf-m-readonly">
          <input id="kc-attempted-username" value="${auth.attemptedUsername}" readonly>
        </span>
      </div>
      <div class="pf-v5-c-input-group__item">
        <button id="reset-login" class="pf-v5-c-button pf-m-control" type="button"
                aria-label="${msg('restartLoginTooltip')}"
                onclick="location.href='${url.loginRestartFlowUrl}'">
          <i class="fa-solid fa-rotate-right" aria-hidden="true"></i>
        </button>
      </div>
    </div>
  </div>
</#macro>

<#macro registrationLayout bodyClass="" displayInfo=false displayMessage=true displayRequiredFields=false>
<!DOCTYPE html>
<html lang="${lang}"<#if realm.internationalizationEnabled> dir="${(locale.rtl)?then('rtl','ltr')}"</#if>>
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Type" content="text/html; charset=UTF-8" />
  <meta name="color-scheme" content="light${darkMode?then(' dark', '')}">
  <meta name="viewport" content="width=device-width, initial-scale=1">

  <#if properties.meta?has_content>
    <#list properties.meta?split(' ') as meta>
      <meta name="${meta?split('==')[0]}" content="${meta?split('==')[1]}"/>
    </#list>
  </#if>
  <title>${title!}</title>
  <#if themeResources?? && themeResources.favicons?has_content>
    <@themeResourceTags.renderFavicons themeResources.favicons url.resourcesPath />
  <#else>
    <link rel="icon" href="${url.resourcesPath}/img/favicon.ico" />
  </#if>
  <link rel="preconnect" href="https://rsms.me/" />
  <link rel="stylesheet" href="https://rsms.me/inter/inter.css" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Saira+Stencil+One&display=swap" rel="stylesheet" />
  <link
    rel="stylesheet"
    href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.2/css/all.min.css"
    integrity="sha512-SnH5WK+bZxgPHs44uWIX+LLJAJ9/2PkPKZ5QiAj6Ta86w+fsb2TkcmfRyVX3pBnMFcV7oQPJkl9QevSCWr3W6A=="
    crossorigin="anonymous"
    referrerpolicy="no-referrer"
  />
  <#if themeResources?? && themeResources.stylesCommon?has_content>
    <@themeResourceTags.renderStyles themeResources.stylesCommon url.resourcesCommonPath />
  <#elseif properties.stylesCommon?has_content>
    <#list properties.stylesCommon?split(' ') as style>
      <link href="${url.resourcesCommonPath}/${style}" rel="stylesheet" />
    </#list>
  </#if>
  <#if themeResources?? && themeResources.styles?has_content>
    <@themeResourceTags.renderStyles themeResources.styles url.resourcesPath />
  <#elseif properties.styles?has_content>
    <#list properties.styles?split(' ') as style>
      <link href="${url.resourcesPath}/${style}" rel="stylesheet" />
    </#list>
  </#if>
  <script type="importmap">
    {
      "imports": {
        "rfc4648": "${url.resourcesCommonPath}/vendor/rfc4648/rfc4648.js"
      }
    }
  </script>
  <#if darkMode>
    <script type="module" async blocking="render">
      <#outputformat "JavaScript">
      const DARK_MODE_CLASS = ${properties.kcDarkModeClass?c};
      const mediaQuery = window.matchMedia("(prefers-color-scheme: dark)");

      updateDarkMode(mediaQuery.matches);
      mediaQuery.addEventListener("change", (event) => updateDarkMode(event.matches));

      function updateDarkMode(isEnabled) {
        const { classList } = document.documentElement;

        if (isEnabled) {
          classList.add(DARK_MODE_CLASS);
        } else {
          classList.remove(DARK_MODE_CLASS);
        }
      }
      </#outputformat>
    </script>
  </#if>
  <#if themeResources?? && themeResources.scripts?has_content>
    <@themeResourceTags.renderScripts themeResources.scripts url.resourcesPath "text/javascript" />
  <#elseif properties.scripts?has_content>
    <#list properties.scripts?split(' ') as script>
      <script src="${url.resourcesPath}/${script}" type="text/javascript"></script>
    </#list>
  </#if>
  <#if scripts??>
    <#list scripts as script>
      <script src="${script}" type="text/javascript"></script>
    </#list>
  </#if>
  <script type="module" src="${url.resourcesPath}/js/passwordVisibility.js"></script>
  <script type="module">
    <#outputformat "JavaScript">
    import { startSessionPolling } from ${(url.resourcesPath + "/js/authChecker.js")?c};

    startSessionPolling(${url.ssoLoginInOtherTabsUrl?c});
    </#outputformat>
  </script>
  <script type="module">
    document.addEventListener("click", (event) => {
      const link = event.target.closest("a[data-once-link]");
      if (!link) {
        return;
      }
      if (link.getAttribute("aria-disabled") === "true") {
        event.preventDefault();
        return;
      }
      const { disabledClass } = link.dataset;
      if (disabledClass) {
        link.classList.add(...disabledClass.trim().split(/\s+/));
      }
      link.setAttribute("role", "link");
      link.setAttribute("aria-disabled", "true");
    });
  </script>
  <#if authenticationSession??>
    <script type="module">
      <#outputformat "JavaScript">
      import { checkAuthSession } from ${(url.resourcesPath + "/js/authChecker.js")?c};

      checkAuthSession(${authenticationSession.authSessionIdHash?c});
      </#outputformat>
    </script>
  </#if>
</head>

<body class="${properties.kcBodyClass!}" data-page-id="login-${pageId}">
<div class="th-shell">
  <aside class="th-brand">
    <div class="th-brand-inner">
      <div class="th-wordmark"><span class="th-hash">#</span>TRAINHARD</div>
      <p class="th-tagline">Self-hosted cycling analytics built on your TrainingPeaks data.</p>
      <ul class="th-features">
        <li><i class="fa-solid fa-chart-line" aria-hidden="true"></i><span>Performance Manager · CTL / ATL / TSB</span></li>
        <li><i class="fa-solid fa-bolt" aria-hidden="true"></i><span>Power curve, MAP &amp; FTP</span></li>
        <li><i class="fa-solid fa-calendar-plus" aria-hidden="true"></i><span>Plan ahead with the forecast</span></li>
      </ul>
      <p class="th-brand-footer">
        <i class="fa-solid fa-shield-halved" aria-hidden="true"></i>
        <span>Local data only — your athletes' files never leave the machine.</span>
      </p>
    </div>
  </aside>

  <main class="th-main">
    <div class="th-card">
      <div class="th-card-header">
        <h1 class="th-title" id="kc-page-title"><#nested "header"></h1>
        <#if realm.internationalizationEnabled && locale.supported?size gt 1>
          <div class="th-language">
            <select aria-label="${msg('languages')}" id="login-select-toggle"
                    onchange="if (this.value) window.location.href=this.value">
              <#list locale.supported?sort_by("label") as l>
                <option value="${l.url}" ${(l.languageTag == locale.currentLanguageTag)?then('selected','')}>
                  ${l.label}
                </option>
              </#list>
            </select>
          </div>
        </#if>
      </div>

      <#if displayRequiredFields>
        <p class="th-required-fields">
          <span class="pf-v5-c-form__label-required">*</span> ${msg("requiredFields")}
        </p>
      </#if>

      <#if auth?has_content && auth.showUsername() && !auth.showResetCredentials()>
        <#nested "show-username">
        <@username />
      </#if>

      <#if displayMessage && message?has_content && (message.type != 'warning' || !isAppInitiatedAction??)>
        <div class="th-alert th-alert-${message.type}" role="alert">
          <#if message.type = 'success'><i class="fa-solid fa-circle-check" aria-hidden="true"></i></#if>
          <#if message.type = 'warning'><i class="fa-solid fa-triangle-exclamation" aria-hidden="true"></i></#if>
          <#if message.type = 'error'><i class="fa-solid fa-circle-exclamation" aria-hidden="true"></i></#if>
          <#if message.type = 'info'><i class="fa-solid fa-circle-info" aria-hidden="true"></i></#if>
          <span>${message.summary}</span>
        </div>
      </#if>

      <#nested "form">

      <#if auth?has_content && auth.showTryAnotherWayLink()>
        <form id="kc-select-try-another-way-form" action="${url.loginAction}" method="post" novalidate="novalidate">
          <input type="hidden" name="tryAnotherWay" value="on"/>
          <a id="try-another-way" href="javascript:document.forms['kc-select-try-another-way-form'].requestSubmit()"
             class="pf-v5-c-button pf-m-secondary pf-m-block pf-v5-u-mt-md">
            ${msg("doTryAnotherWay")}
          </a>
        </form>
      </#if>

      <#if switchOrganizationEnabled?? && switchOrganizationEnabled>
        <form id="kc-switch-organization-form" action="${url.loginAction}" method="post" novalidate="novalidate">
          <input type="hidden" name="switchOrganization" value="true"/>
          <a id="switch-organization" href="javascript:document.forms['kc-switch-organization-form'].requestSubmit()"
             class="pf-v5-c-button pf-m-secondary pf-m-block pf-v5-u-mt-md">
            ${msg("doSwitchOrganization")}
          </a>
        </form>
      </#if>

      <#nested "socialProviders">
      <#if displayInfo>
        <div id="kc-info" class="th-info"><#nested "info"></div>
      </#if>
    </div>
  </main>
</div>
</body>
</html>
</#macro>
