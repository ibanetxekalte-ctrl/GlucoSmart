(function(){
  'use strict';
  // Menú móvil
  var b=document.getElementById('burger'), m=document.getElementById('menu');
  if(b&&m){
    b.addEventListener('click',function(){var o=m.classList.toggle('open');b.setAttribute('aria-expanded',o)});
    m.addEventListener('click',function(e){if(e.target.tagName==='A'){m.classList.remove('open');b.setAttribute('aria-expanded','false')}});
  }
  var y=document.getElementById('year'); if(y) y.textContent=new Date().getFullYear();

  // Formulario -> mailto con asunto y cuerpo bien formados
  var f=document.getElementById('contactForm');
  if(f){f.addEventListener('submit',function(e){
    e.preventDefault();
    var n=document.getElementById('f-nombre').value.trim(),
        c=document.getElementById('f-email').value.trim(),
        t=document.getElementById('f-msg').value.trim();
    var body='Nombre: '+n+'\nCorreo: '+c+'\n\n'+t;
    window.location.href='mailto:glucosmart@glucosmart.com?subject='+encodeURIComponent('Contacto desde la web GlucoSmart')+'&body='+encodeURIComponent(body);
  })}

  // Gráfica de la simulación (SVG sin dependencias)
  var D=window.GLUCO_DATA, el=document.getElementById('chart');
  if(!D||!el) return;
  var fmt=function(n,d){return n.toFixed(d).replace('.',',')};
  var g=D.map(function(r){return r.g});
  var inRange=g.filter(function(x){return x>=80&&x<=130}).length;
  var set=function(id,v){var n=document.getElementById(id);if(n)n.textContent=v};
  set('kTir',Math.round(inRange/D.length*100)+'%');
  set('kMinMax',fmt(Math.min.apply(null,g),1)+'–'+fmt(Math.max.apply(null,g),1));
  set('kIns',fmt(D.reduce(function(a,r){return a+r.u},0),2)+' U');
  set('kSusp',D.filter(function(r){return r.e==='SUSPENDIDO_SEGURIDAD'}).length);

  var W=900,H=380,L=54,R=16,T=14,B=44,pw=W-L-R,ph=H-T-B,tMax=360,gMin=60,gMax=160;
  var X=function(t){return L+t/tMax*pw}, Y=function(v){return T+(gMax-v)/(gMax-gMin)*ph};
  var s='<svg viewBox="0 0 '+W+' '+H+'" xmlns="http://www.w3.org/2000/svg" font-family="system-ui,sans-serif" font-size="12">';
  // comidas
  [[30,105,'25 g'],[210,270,'18 g']].forEach(function(c){
    s+='<rect x="'+X(c[0])+'" y="'+T+'" width="'+(X(c[1])-X(c[0]))+'" height="'+ph+'" fill="#5fe0cc" opacity=".08"/>';
    s+='<text x="'+(X(c[0])+6)+'" y="'+(T+16)+'" fill="#7fe0d1">Comida '+c[2]+'</text>';
  });
  // banda objetivo
  s+='<rect x="'+L+'" y="'+Y(130)+'" width="'+pw+'" height="'+(Y(80)-Y(130))+'" fill="#5fe0cc" opacity=".12"/>';
  [80,130].forEach(function(v){s+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+Y(v)+'" y2="'+Y(v)+'" stroke="#5fe0cc" stroke-dasharray="5 4" opacity=".7"/>'});
  // rejilla y ejes
  [60,80,100,120,140,160].forEach(function(v){
    s+='<text x="'+(L-8)+'" y="'+(Y(v)+4)+'" fill="#8ea5bb" text-anchor="end">'+v+'</text>';
    if(v!==80&&v!==130) s+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+Y(v)+'" y2="'+Y(v)+'" stroke="#fff" opacity=".06"/>';
  });
  for(var t=0;t<=360;t+=60){
    s+='<text x="'+X(t)+'" y="'+(H-22)+'" fill="#8ea5bb" text-anchor="middle">'+(t/60)+' h</text>';
    s+='<line x1="'+X(t)+'" x2="'+X(t)+'" y1="'+T+'" y2="'+(T+ph)+'" stroke="#fff" opacity=".05"/>';
  }
  s+='<text x="14" y="'+(T+ph/2)+'" fill="#8ea5bb" transform="rotate(-90 14 '+(T+ph/2)+')" text-anchor="middle">mg/dL</text>';
  // eventos
  s+='<rect x="'+(X(115))+'" y="'+T+'" width="'+(X(125)-X(115))+'" height="'+ph+'" fill="#d64545" opacity=".28"/>';
  s+='<text x="'+X(120)+'" y="'+(T+ph-8)+'" fill="#ff8a8a" text-anchor="middle">Fallo sensor</text>';
  s+='<rect x="'+(X(195))+'" y="'+T+'" width="'+(X(210)-X(195))+'" height="'+ph+'" fill="#a56cf0" opacity=".28"/>';
  s+='<text x="'+X(202)+'" y="'+(T+ph-8)+'" fill="#c7a4ff" text-anchor="middle">Oclusión</text>';
  // series
  var line=function(key,color,w,dash){
    var d='',pen=false;
    D.forEach(function(r){var v=r[key];if(v===null||v===undefined){pen=false;return}
      d+=(pen?'L':'M')+X(r.t).toFixed(1)+' '+Y(v).toFixed(1)+' ';pen=true});
    return '<path d="'+d+'" fill="none" stroke="'+color+'" stroke-width="'+w+'" stroke-linejoin="round" stroke-linecap="round"'+(dash?' stroke-dasharray="'+dash+'"':'')+'/>';
  };
  s+=line('s','#f5b942',1.6,'');
  s+=line('g','#4db8f5',2.6,'');
  D.forEach(function(r){if(r.e==='SUSPENDIDO_SEGURIDAD')s+='<circle cx="'+X(r.t)+'" cy="'+Y(r.g)+'" r="3.5" fill="#fff" stroke="#4db8f5" stroke-width="1.5"><title>Suspensión preventiva · min '+r.t+' · '+fmt(r.g,1)+' mg/dL</title></circle>'});
  D.forEach(function(r){if(r.u>0)s+='<rect x="'+(X(r.t)-2)+'" y="'+(T+ph-6-r.u*20)+'" width="4" height="'+(r.u*20)+'" fill="#f5b942" opacity=".85"><title>Insulina '+fmt(r.u,2)+' U · min '+r.t+'</title></rect>'});
  s+='</svg>';
  el.innerHTML=s;
})();
