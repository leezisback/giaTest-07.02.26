(function(){
  const slider = document.querySelector("[data-slider]");
  if(!slider) return;

  const imgs = Array.from(slider.querySelectorAll("img[data-slide]"));
  const btnPrev = slider.querySelector("[data-prev]");
  const btnNext = slider.querySelector("[data-next]");

  let idx = 0;
  let timer = null;

  function show(i){
    imgs.forEach((im, k) => im.classList.toggle("active", k === i));
    idx = i;
  }

  function next(){
    show((idx + 1) % imgs.length);
  }
  function prev(){
    show((idx - 1 + imgs.length) % imgs.length);
  }

  btnNext && btnNext.addEventListener("click", () => { next(); restart(); });
  btnPrev && btnPrev.addEventListener("click", () => { prev(); restart(); });

  function restart(){
    if(timer) clearInterval(timer);
    timer = setInterval(next, 3000);
  }

  show(0);
  restart();
})();
