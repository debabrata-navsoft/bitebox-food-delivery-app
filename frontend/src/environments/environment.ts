export const environment = {
  production: false,
  baseUrl: 'http://localhost:8000/api/v1',
  wsUrl: 'ws://localhost:8000/ws/',

  map: {
    tileUrl: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19,
  },

  // Footer links; empty ones are hidden. No secrets in this file (it ships to the browser).
  links: {
    social: { facebook: '', instagram: '', youtube: '', linkedin: '', x: '' },
    apps: { googlePlay: '', appStore: '' },
  },

  support: {
    phone: '1800 123 2483',
    email: 'support@bitebox.example',
    hours: 'Every day, 8 AM to 11 PM',
    address: 'BiteBox Foods, 4th Floor, Maple Court, Sunview Road, Bengaluru 560001',
  },
};

// // Django API backend (http://localhost:8000/api/v1).
// // From a phone on the same Wi-Fi, use your PC's LAN IP instead, e.g.
// // baseUrl: 'http://192.168.0.12:8000/api/v1', wsUrl: 'ws://192.168.0.12:8000/ws/'
// export const environment = {
//   production: false,
//   baseUrl: 'http://localhost:8000/api/v1',
//   wsUrl: 'ws://localhost:8000/ws/',

//   map: {
//     tileUrl: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
//     attribution:
//       '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
//     maxZoom: 19,
//   },

//   // Footer links; empty ones are hidden. No secrets in this file (it ships to the browser).
//   links: {
//     social: { facebook: '', instagram: '', youtube: '', linkedin: '', x: '' },
//     apps: { googlePlay: '', appStore: '' },
//   },

//   // Contact us / Help center. Placeholder details: replace with the company's real ones.
//   support: {
//     phone: '1800 123 2483',
//     email: 'support@bitebox.example',
//     hours: 'Every day, 8 AM to 11 PM',
//     address: 'BiteBox Foods, 4th Floor, Maple Court, Sunview Road, Bengaluru 560001',
//   },
// };
