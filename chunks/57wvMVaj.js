function n(r,e){return r.includes("en")?e==="/zh-CN"?"/":e.startsWith("/zh-CN")?e.replace("/zh-CN",""):e:e.startsWith("/zh-CN")?e:e==="/"?"/zh-CN":`/zh-CN${e}`}export{n as g};
