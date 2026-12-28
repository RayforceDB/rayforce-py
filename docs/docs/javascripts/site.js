/* Navigation and landing behaviours, trimmed from rayforcedb.com's
   docs/javascripts/main.js and landing.js. */
document.addEventListener('DOMContentLoaded', () => {
  'use strict';

  // Mobile nav toggle (the hamburger also closes Material's drawer).
  const navToggle = document.querySelector('.nav-toggle');
  const navLinks = document.querySelector('.nav-links');
  if (navToggle && navLinks) {
    const closeNavigation = () => {
      navLinks.classList.remove('open');
      navToggle.classList.remove('open');
      navToggle.setAttribute('aria-expanded', 'false');
      document.body.classList.remove('nav-open');
    };
    navToggle.addEventListener('click', () => {
      const drawer = document.querySelector('#__drawer');
      if (drawer && drawer.checked) {
        drawer.checked = false;
        drawer.dispatchEvent(new Event('change', { bubbles: true }));
        return;
      }
      const isOpen = navLinks.classList.toggle('open');
      navToggle.classList.toggle('open', isOpen);
      navToggle.setAttribute('aria-expanded', String(isOpen));
      document.body.classList.toggle('nav-open', isOpen);
    });
    navLinks.querySelectorAll('a, label').forEach((item) => item.addEventListener('click', closeNavigation));
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') closeNavigation();
    });
    window.addEventListener('resize', () => {
      if (window.innerWidth > 1219) closeNavigation();
    });
  }

  // Nav border on scroll.
  const nav = document.querySelector('.nav');
  if (nav) {
    const updateNav = () => nav.classList.toggle('nav-scrolled', window.scrollY > 32);
    window.addEventListener('scroll', updateNav, { passive: true });
    updateNav();
  }

  // Landing sections fade in as they scroll into view.
  const reveals = document.querySelectorAll('.reveal');
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduceMotion || !('IntersectionObserver' in window)) {
    reveals.forEach((el) => el.classList.add('is-visible'));
  } else {
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add('is-visible');
        observer.unobserve(entry.target);
      });
    }, { threshold: 0.14, rootMargin: '0px 0px -6% 0px' });
    reveals.forEach((el) => observer.observe(el));
  }
});
