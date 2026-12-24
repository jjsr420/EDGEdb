'use strict';
// The explorer and offline reading editions share the EDGEkit REDnode HUD.
const assert = require('node:assert/strict');
module.exports = async function checkHud(page) {
  const result = await page.evaluate(async () => {
    const fonts = await Promise.all(['700 22px "Chakra Petch"', '500 16px "Rajdhani"', '400 12px "JetBrains Mono"']
      .map(font => document.fonts.load(font)));
    await document.fonts.ready;
    const style = getComputedStyle(document.body);
    return [style.colorScheme, style.backgroundColor,
      ...['--yellow','--cyan','--line'].map(k=>style.getPropertyValue(k).trim()),
      ...fonts.map(faces=>faces.length>0 && faces.every(face=>face.status==='loaded'))];
  });
  assert.deepEqual(result, ['dark','rgb(8, 9, 13)','#fcee0a','#19f3ff','#262c3d',true,true,true],
    'Missing EDGE theme or embedded fonts on '+page.url());
};
