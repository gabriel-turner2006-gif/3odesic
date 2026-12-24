// www.3odesic.com/<anything> -> https://3odesic.com/<anything>, query string kept.
export default {
  fetch(request) {
    const url = new URL(request.url);
    url.protocol = 'https:';
    url.hostname = '3odesic.com';
    return Response.redirect(url.href, 301);
  },
};
