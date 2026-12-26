// Streamlit keeps the scroll position when the page changes, which hides the answer on a phone.
let shown = null;

export default function ({ data }) {
  if (shown !== null && shown !== data.page) {
    document.querySelector('[data-testid="stMain"]')?.scrollTo(0, 0);
  }
  shown = data.page;
}
