// The GitHub token remembered in this browser (localStorage), only when the user ticked
// "Remember" on the start page. app.py sends one action at a time in `data`:
//   load:   read the saved token and report it as `loaded` ("" when there is none)
//   save:   keep `data.value`
//   forget: remove it
//   idle:   nothing
// Storage that the browser blocks (private mode, policies) counts as "nothing saved".
//
// `load` answers once per page: Streamlit calls this function again when it redraws the element
// (e.g. when Next starts a run), and a second answer would start a rerun that cuts that run short,
// so Next needed a second click.
export default function (component) {
  const { data, setTriggerValue } = component;
  const key = data.key;
  try {
    if (data.action === 'load') {
      if (window.imTokenLoaded) return;
      window.imTokenLoaded = true;
      setTriggerValue('loaded', window.localStorage.getItem(key) || '');
    } else if (data.action === 'save' && data.value) {
      window.localStorage.setItem(key, data.value);
    } else if (data.action === 'forget') {
      window.localStorage.removeItem(key);
    }
  } catch (e) {
    if (data.action === 'load') setTriggerValue('loaded', '');
  }
}
