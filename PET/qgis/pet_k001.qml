<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.34" styleCategories="Symbology">
 <pipe>
  <provider><resampling enabled="false" maxOversampling="2" zoomedInResamplingMethod="nearestNeighbour" zoomedOutResamplingMethod="nearestNeighbour"/></provider>
  <rasterrenderer type="singlebandpseudocolor" band="1" opacity="1" alphaBand="-1" classificationMin="-100" classificationMax="1000" nodataColor="">
   <rastershader>
    <colorrampshader colorRampType="DISCRETE" classificationMode="3" clip="0" minimumValue="-100" maximumValue="1000" labelPrecision="0">
     <item alpha="255" value="19" label="<= 19 °C" color="#7bccc4"/><item alpha="255" value="21" label="> 19 - 21 °C" color="#a8ddb5"/><item alpha="255" value="23" label="> 21 - 23 °C" color="#ccebc5"/><item alpha="255" value="25" label="> 23 - 25 °C" color="#e0f3db"/><item alpha="255" value="27" label="> 25 - 27 °C" color="#f7fce2"/><item alpha="255" value="29" label="> 27 - 29 °C" color="#fff7e5"/><item alpha="255" value="31" label="> 29 - 31 °C" color="#fee8c8"/><item alpha="255" value="33" label="> 31 - 33 °C" color="#fdd49e"/><item alpha="255" value="35" label="> 33 - 35 °C" color="#fdbb84"/><item alpha="255" value="37" label="> 35 - 37 °C" color="#fc8d59"/><item alpha="255" value="39" label="> 37 - 39 °C" color="#ef6548"/><item alpha="255" value="41" label="> 39 - 41 °C" color="#d7301f"/><item alpha="255" value="43" label="> 41 - 43 °C" color="#b30000"/><item alpha="255" value="45" label="> 43 - 45 °C" color="#7f0000"/><item alpha="255" value="47" label="> 45 - 47 °C" color="#54278f"/><item alpha="255" value="1000" label="> 47 °C" color="#3f007d"/>
    </colorrampshader>
   </rastershader>
  </rasterrenderer>
  <brightnesscontrast brightness="0" contrast="0" gamma="1"/>
  <huesaturation saturation="0" colorizeOn="0"/>
  <rasterresampler maxOversampling="2"/>
 </pipe>
 <blendMode>0</blendMode>
</qgis>
