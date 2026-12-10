/* ============================================================
   mfa-authenticate.js
   Rôle : initialise le parcours WebAuthn fourni par django-allauth.
   Pages concernées : vérification en deux étapes.
   Accroches : .js-mfa-webauthn.
   ============================================================ */

const authenticateButton = document.querySelector(".js-mfa-webauthn");

if (authenticateButton) {
  const authenticateForm = window.allauth?.webauthn?.forms?.authenticateForm;
  const credentialId = authenticateButton.dataset.credentialId;
  const optionsId = authenticateButton.dataset.optionsId;

  if (authenticateForm && credentialId && optionsId) {
    authenticateForm({
      ids: {
        authenticate: authenticateButton.id,
        credential: credentialId,
        data: optionsId,
      },
    });
  }
}
