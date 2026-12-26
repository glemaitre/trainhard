<#macro show social>
  <#assign useGrid = (social.providers?size gt 3)>
  <div id="kc-social-providers">
    <ul class="th-social-list<#if useGrid> th-social-grid</#if>">
      <#list social.providers as p>
        <li>
          <a data-once-link data-disabled-class="${properties.kcFormSocialAccountListButtonDisabledClass!}"
             id="social-${p.alias}" class="pf-v5-c-button pf-m-tertiary pf-m-block th-social-button"
             href="${p.loginUrl}">
            <#if p.iconClasses?has_content>
              <span class="${p.iconClasses!}">${msg("signInWithProvider", p.displayName!)}</span>
            <#else>
              <#switch p.providerId>
                <#case "github"><#case "instagram"><#case "twitter"><#case "google"><#case "facebook">
                <#case "gitlab"><#case "linkedin-openid-connect"><#case "microsoft"><#case "bitbucket">
                <#case "stackoverflow"><#case "paypal"><#case "openshift-v4">
                  <img src="${url.resourcesPath}/img/social/${p.providerId}.svg" aria-hidden="true" alt="">
                  <#break>
                <#default>
                  <img src="${url.resourcesPath}/img/social/default.svg" aria-hidden="true" alt="">
              </#switch>
              <span>${msg("signInWithProvider", p.displayName!)}</span>
            </#if>
          </a>
        </li>
      </#list>
    </ul>
    <div class="kc-login-divider"><span>or with email</span></div>
  </div>
</#macro>
