// A fixed-size WebGL mesh: no triangulation across a missing DSM sample.
export function createSurface(canvas, dem, layer, texture, report) {
  const gl = canvas.getContext('webgl', {alpha:false, antialias:true});
  if (!gl) throw new Error('WebGL unavailable. Use the 2D DSM height layer instead.');
  const vertex = `attribute vec3 pos; attribute vec2 uv; uniform vec4 camera;
    uniform float aspect; varying vec2 vuv; varying float height;
    void main(){float c=cos(camera.x), s=sin(camera.x), ct=cos(camera.y), st=sin(camera.y);
      float x=c*pos.x-s*pos.y, y=s*pos.x+c*pos.y, z=pos.z*camera.w;
      gl_Position=vec4(x*camera.z/aspect,(-y*ct+z*st)*camera.z,(-y*st-z*ct)*.2,1.);
      gl_PointSize=2.; height=pos.z+.5; vuv=uv;}`;
  const fragment = `precision mediump float; varying vec2 vuv; varying float height;
    uniform sampler2D ortho; uniform bool rgb;
    void main(){vec4 t=texture2D(ortho,vuv);vec3 ramp=mix(vec3(.17,.36,.47),vec3(.85,.78,.47),height);
      bool inside=all(greaterThanEqual(vuv,vec2(0.))) && all(lessThanEqual(vuv,vec2(1.)));
      gl_FragColor=vec4(rgb && inside ? mix(ramp,t.rgb,t.a) : ramp,1.);}`;
  const program=gl.createProgram(), shaders=[];
  for(const [type,source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]){
    const sh=gl.createShader(type); gl.shaderSource(sh,source);gl.compileShader(sh);
    if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(sh));
    gl.attachShader(program,sh);shaders.push(sh);
  }
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const vertices=[],indices=[],points=[], b=layer.bounds, span=Math.max(dem.dx*dem.w,dem.dy*dem.h);
  const [lo,hi]=dem.range;
  for(let j=0;j<dem.h;j++)for(let i=0;i<dem.w;i++){
    const x=dem.x+i*dem.dx,y=dem.y+j*dem.dy,z=dem.values[j*dem.w+i];
    vertices.push((i-(dem.w-1)/2)*dem.dx/span,(j-(dem.h-1)/2)*dem.dy/span,
      z===null?0:(z-lo)/Math.max(hi-lo,.001)-.5,(x-b[0])/(b[2]-b[0]),(y-b[1])/(b[3]-b[1]));
    if(z!==null)points.push(j*dem.w+i);
    if(j+1<dem.h && i+1<dem.w){
      const a=j*dem.w+i, quad=[a,a+1,a+dem.w,a+1,a+dem.w+1,a+dem.w];
      for(let k=0;k<6;k+=3) if(quad.slice(k,k+3).every(ix=>dem.values[ix]!==null))
        indices.push(...quad.slice(k,k+3));
    }
  }
  const buf=gl.createBuffer(), idx=gl.createBuffer(), cloud=gl.createBuffer(), tex=gl.createTexture();
  gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(vertices),gl.STATIC_DRAW);
  for(const [key,n,offset] of [['pos',3,0],['uv',2,12]]){
    const loc=gl.getAttribLocation(program,key);gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,n,gl.FLOAT,false,20,offset);
  }
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,idx);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(indices),gl.STATIC_DRAW);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,cloud);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(points),gl.STATIC_DRAW);
  gl.bindTexture(gl.TEXTURE_2D,tex);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,texture);
  gl.enable(gl.DEPTH_TEST);
  let yaw=-.2,tilt=.8,zoom=1.62,gain=.13,rgb=true,asPoints=false;
  const camera=gl.getUniformLocation(program,'camera'), aspect=gl.getUniformLocation(program,'aspect'), color=gl.getUniformLocation(program,'rgb');
  function draw(){
    const d=Math.min(2,devicePixelRatio||1);
    const w=Math.max(1,Math.round(canvas.clientWidth*d)),h=Math.max(1,Math.round(canvas.clientHeight*d));
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
    gl.viewport(0,0,w,h);gl.clearColor(.055,.086,.10,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.uniform4f(camera,yaw,tilt,zoom*Math.min(1,w/h),gain);gl.uniform1f(aspect,w/h);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,asPoints?cloud:idx);gl.uniform1i(color,rgb?1:0);
    gl.drawElements(asPoints?gl.POINTS:gl.TRIANGLES,asPoints?points.length:indices.length,gl.UNSIGNED_SHORT,0);
  }
  draw();
  report(`${dem.w} × ${dem.h} DSM grid · ${indices.length/3} triangles · gaps excluded`);
  return {draw, orbit(dx,dy){yaw+=dx*.01;tilt=Math.max(.05,Math.min(1.48,tilt+dy*.008));draw();},
    zoom(f){zoom=Math.max(.7,Math.min(8,zoom*f));draw();}, gain(v){gain=v;draw();}, rgb(v){rgb=v;draw();},
    points(v){asPoints=v;draw();report(v?`${points.length.toLocaleString()} valid DSM samples · derived points, not a native point cloud`:
      `${dem.w} × ${dem.h} DSM grid · ${indices.length/3} triangles · gaps excluded`);},
    reset(){yaw=-.2;tilt=.8;zoom=1.62;draw();}, destroy(){gl.deleteBuffer(buf);gl.deleteBuffer(idx);gl.deleteBuffer(cloud);gl.deleteTexture(tex);
      gl.deleteProgram(program);shaders.forEach(s=>gl.deleteShader(s));gl.getExtension('WEBGL_lose_context')?.loseContext();}};
}
