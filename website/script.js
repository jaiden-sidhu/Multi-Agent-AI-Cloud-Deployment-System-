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

const faqItems = [
  {
    toggle: document.getElementById('faq-toggle'),
    answer: document.getElementById('faq-answer'),
    defaultText: 'Do you offer website hosting?',
    hideText: 'Hide hosting answer'
  },
  {
    toggle: document.getElementById('faq-toggle-2'),
    answer: document.getElementById('faq-answer-2'),
    defaultText: 'How do I contact support?',
    hideText: 'Hide support answer'
  }
];

if (faqItems[1].toggle && faqItems[1].answer) {
  faqItems[1].toggle.setAttribute('aria-controls', 'faq-answer-2');
}

faqItems.forEach(({ toggle, answer, defaultText, hideText }) => {
  if (toggle && answer) {
    toggle.addEventListener('click', () => {
      answer.hidden = !answer.hidden;
      toggle.setAttribute('aria-expanded', String(!answer.hidden));
      toggle.textContent = answer.hidden ? defaultText : hideText;
    });
  }
});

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
