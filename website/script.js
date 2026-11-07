const page = document.body;
const header = document.querySelector('.header-inner');

if (header) {
  const themeToggle = document.createElement('button');
  themeToggle.type = 'button';
  themeToggle.id = 'theme-toggle';
  themeToggle.className = 'theme-toggle';
  themeToggle.setAttribute('aria-pressed', 'false');
  header.appendChild(themeToggle);

  const setTheme = (isDark) => {
    page.classList.toggle('dark-theme', isDark);
    themeToggle.setAttribute('aria-pressed', String(isDark));
    themeToggle.textContent = isDark ? 'Use light theme' : 'Use dark theme';
  };

  setTheme(localStorage.getItem('sidhusolutions-theme') === 'dark');

  themeToggle.addEventListener('click', () => {
    const isDark = !page.classList.contains('dark-theme');
    setTheme(isDark);
    localStorage.setItem('sidhusolutions-theme', isDark ? 'dark' : 'light');
  });
}

const toggle = document.getElementById('faq-toggle');
const answer = document.getElementById('faq-answer');

if (toggle && answer) {
  toggle.addEventListener('click', () => {
    answer.hidden = !answer.hidden;
    toggle.setAttribute('aria-expanded', String(!answer.hidden));
    toggle.textContent = answer.hidden
      ? 'Do you offer website hosting?'
      : 'Hide hosting answer';
  });
}

const contactForm = document.getElementById('contact-form');
const formStatus = document.getElementById('form-status');

if (contactForm && formStatus) {
  contactForm.addEventListener('submit', (event) => {
    event.preventDefault();

    if (!contactForm.checkValidity()) {
      formStatus.textContent = 'Please complete each field before sending.';
      formStatus.className = 'form-status error';
      contactForm.reportValidity();
      return;
    }

    formStatus.textContent = 'Thanks! Your message is ready to be reviewed.';
    formStatus.className = 'form-status success';
    contactForm.reset();
  });
}
