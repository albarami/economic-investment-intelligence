"""Invented trade keys: coverage controls D1-D5 and memory behaviour D6."""

import hashlib
import json
import resource
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from custodian.tests.fixtures.atlas.invented import (
    bind_bodies,
    configuration,
    plain_bodies,
    write_files,
)
from custodian.tests.test_atlas_product_levels import level_input
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.atlas import parse as parser
from eii_custodian.publicdata.atlas.config import FINISHED, AtlasError, Config

# Recorded from the unchanged base in the archived scratch tree; see D4 receipt.
BASE_SNAPSHOTS = json.loads(
    """{"dictionary-high":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"}},"publisher_mapping":"pending","raw":5,"selected":3}},"dictionary-low":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"}},"publisher_mapping":"pending","raw":5,"selected":3}},"distinct-country_partner_product_year":{"files":{"pub_atlas_country_partner_product_year.jsonl":"f3fafa71d8656d212e08ca40fb6b418a420be52632efe0d4b940e81fd0b55076","pub_atlas_country_product_year.jsonl":"6def46dd1a5b497827c688c4036eac8b7bae17e7458cab32b5e068d95a755be1","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"e3f1a0813697e4758a6f84e8266e897c716f4228ed48c6a61b616e042bb8624e","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"89e49bb2b1a2eb2d776ca02b817c0fbdc36e78944b5fd02d644e406f97ebb3f4"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":["000002","000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"partners":["00A"],"products":["000001"],"raw":1,"selected":1,"year":2089},{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":["000002","000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"partners":["00A"],"products":["000001"],"raw":1,"selected":1,"year":2090},{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00Q"],"missing_products":["000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"partners":["00A","00B"],"products":["000001","000002"],"raw":4,"selected":3,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":6,"selected":5},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":["000002","000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"products":["000001"],"raw":1,"selected":1,"year":2089},{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":["000002","000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"products":["000001"],"raw":1,"selected":1,"year":2090},{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":["000002","000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":4,"selected":3}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":5,"sha256":"f3fafa71d8656d212e08ca40fb6b418a420be52632efe0d4b940e81fd0b55076"},"pub_atlas_country_product_year":{"rows":3,"sha256":"6def46dd1a5b497827c688c4036eac8b7bae17e7458cab32b5e068d95a755be1"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":12,"sha256":"e3f1a0813697e4758a6f84e8266e897c716f4228ed48c6a61b616e042bb8624e"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":12,"sha256":"89e49bb2b1a2eb2d776ca02b817c0fbdc36e78944b5fd02d644e406f97ebb3f4"}},"publisher_mapping":"pending","raw":10,"selected":8}},"distinct-country_product_year":{"files":{"pub_atlas_country_partner_product_year.jsonl":"85b71e8df33995bb8c88e6ca820d6f37efad89b4feedb0b83b28b462f7856ac3","pub_atlas_country_product_year.jsonl":"71605541875c927e6ed8828e6f4f581b65328e40a4edd944734e702c1351f328","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"e3f1a0813697e4758a6f84e8266e897c716f4228ed48c6a61b616e042bb8624e","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"89e49bb2b1a2eb2d776ca02b817c0fbdc36e78944b5fd02d644e406f97ebb3f4"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":["000002","000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2089},{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":["000002","000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2090},{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":["000002","000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":3,"excluded_coverage":[],"raw":9,"selected":6},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":["000002","000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"products":["000001"],"raw":1,"selected":1,"year":2089},{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":["000002","000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"products":["000001"],"raw":1,"selected":1,"year":2090},{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":["000003","000004","000005","000006","000007","000008","000009","000010","000011","000012"],"products":["000001","000002"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":5,"selected":4}},"excluded":4,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":6,"sha256":"85b71e8df33995bb8c88e6ca820d6f37efad89b4feedb0b83b28b462f7856ac3"},"pub_atlas_country_product_year":{"rows":4,"sha256":"71605541875c927e6ed8828e6f4f581b65328e40a4edd944734e702c1351f328"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":12,"sha256":"e3f1a0813697e4758a6f84e8266e897c716f4228ed48c6a61b616e042bb8624e"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":12,"sha256":"89e49bb2b1a2eb2d776ca02b817c0fbdc36e78944b5fd02d644e406f97ebb3f4"}},"publisher_mapping":"pending","raw":14,"selected":10}},"excluded":{"files":{"pub_atlas_country_partner_product_year.jsonl":"edd7985b17f341514572c8de266b0a04ec1d84a44c041937ebc6cda713de343d","pub_atlas_country_product_year.jsonl":"eab3b0173e8c364ccbba4495eda4c72a42b4e23a839834b7cf3892cc4ea4f4af","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":4,"excluded_coverage":[{"rows":3,"year":2090}],"raw":6,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":2,"excluded_coverage":[{"rows":1,"year":2090}],"raw":3,"selected":1}},"excluded":6,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"edd7985b17f341514572c8de266b0a04ec1d84a44c041937ebc6cda713de343d"},"pub_atlas_country_product_year":{"rows":1,"sha256":"eab3b0173e8c364ccbba4495eda4c72a42b4e23a839834b7cf3892cc4ea4f4af"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"}},"publisher_mapping":"pending","raw":9,"selected":3}},"grain-high":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"}},"publisher_mapping":"pending","raw":5,"selected":3}},"grain-low":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"}},"publisher_mapping":"pending","raw":5,"selected":3}},"leaf":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"2080ea734c076e7c73c06a09cde0ff768bc2ceff38f5cc68376d58e739e35a83","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"e24d01463386e832bfc96a00970422f9e05a49b50d947075227cb173b3ce4177"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"2080ea734c076e7c73c06a09cde0ff768bc2ceff38f5cc68376d58e739e35a83"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"e24d01463386e832bfc96a00970422f9e05a49b50d947075227cb173b3ce4177"}},"publisher_mapping":"pending","raw":5,"selected":3}},"mixed":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"d16d99bf31e7b2b21f85861e8e73d3b39df001db81269f7643c3e99abe3424eb","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"f65e033489f7b2c9da37c30e539f17f3d4cb72f63570442e73ccc0497bd761f8"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":["900101"],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":["900101"],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":5,"sha256":"d16d99bf31e7b2b21f85861e8e73d3b39df001db81269f7643c3e99abe3424eb"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":5,"sha256":"f65e033489f7b2c9da37c30e539f17f3d4cb72f63570442e73ccc0497bd761f8"}},"publisher_mapping":"pending","raw":5,"selected":3}},"narrower":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"}},"publisher_mapping":"pending","raw":5,"selected":3}},"plain":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"}},"publisher_mapping":"pending","raw":5,"selected":3}},"total-high":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"}},"publisher_mapping":"pending","raw":5,"selected":3}},"total-low":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"}},"publisher_mapping":"pending","raw":5,"selected":3}},"trade-high":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"}},"publisher_mapping":"pending","raw":5,"selected":3}},"trade-low":{"files":{"pub_atlas_country_partner_product_year.jsonl":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7","pub_atlas_country_product_year.jsonl":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14","pub_atlas_cppy_country.jsonl":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e","pub_atlas_cppy_product.jsonl":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad","pub_atlas_cpy_country.jsonl":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21","pub_atlas_cpy_product.jsonl":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"},"report":{"by_grain":{"country_partner_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_partners":["00B","00Q"],"missing_products":[],"partners":["00A"],"products":["000001"],"raw":3,"selected":2,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":3,"selected":2},"country_product_year":{"coverage":[{"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","missing_cells":"absence is not zero","missing_products":[],"products":["000001"],"raw":2,"selected":1,"year":2091}],"excluded":1,"excluded_coverage":[],"raw":2,"selected":1}},"excluded":2,"finished_only":true,"hs_detail":"configured revision only; no concordance inferred","hs_revision":"invented-HS-A","outputs":{"pub_atlas_country_partner_product_year":{"rows":2,"sha256":"d2ec570ae594b1b7b2eb64ec6212a1ef59d22fe93b7cfc8dd9f0ae962768eed7"},"pub_atlas_country_product_year":{"rows":1,"sha256":"a7331315abb074ead8c6924f7fc450b08cc8f74479b3d18bc6092031a4babf14"},"pub_atlas_cppy_country":{"rows":3,"sha256":"fc3b0ebb18c0bd409bd5b07e7b861c5d90ad1b94f87c64985be2499919a0bd3e"},"pub_atlas_cppy_product":{"rows":1,"sha256":"1efc8cd39520805e62612fc77c84effed2995042de4b26b0643678d0a2d120ad"},"pub_atlas_cpy_country":{"rows":3,"sha256":"5ade31de91b883dab4b99f317ff2bd864d0945d6851895af3860439fe056fd21"},"pub_atlas_cpy_product":{"rows":1,"sha256":"ed4016d9a5e67870a4d628ab587fe7bc326ec046687d60d8872e2216273a879c"}},"publisher_mapping":"pending","raw":5,"selected":3}}}"""
)


def _rows(grain, count=12):
    """Distinct keys with alternating, nonconsecutive year blocks."""
    rows = []
    for index in range(count):
        year = str(2091 - index % 3)
        product = f"{index // 3 + 1:06d}"
        countries = ["00A"] if grain == FINISHED[0] else ["00A", "00B"]
        rows.append([year, *countries, product, "invented-HS-A", "0"])
    return rows


def _input(tmp_path, grain, groups):
    """Retarget invented identities and bounds, retaining both grain contracts."""
    raw, bodies = configuration(), plain_bodies()
    raw.update(period_first=2089, period_last=2091)
    bodies["invented-product.csv"] = (
        "code,description,revision\n"
        + "".join(
            f"{index:06d},Invented product,invented-HS-A\n" for index in range(1, 13)
        )
    ).encode()
    raw["downloads"][-1]["rows"] = [12, 12]
    cfg = Config.from_mapping(bind_bodies(raw, bodies))
    downloads = [d for d in cfg.downloads if d.kind != grain]
    template = next(d for d in cfg.downloads if d.kind == grain)
    bodies = {
        name: body
        for name, body in bodies.items()
        if name in {d.name for d in downloads}
    }
    for index, rows in enumerate(groups):
        name = f"invented-{grain}-{index}.csv"
        body = (
            ",".join(template.header)
            + "\n"
            + "".join(",".join(row) + "\n" for row in rows)
        ).encode()
        bodies[name] = body
        downloads.append(
            replace(
                template,
                name=name,
                bytes=len(body),
                md5=hashlib.md5(body).hexdigest(),
                observed_sha256=hashlib.sha256(body).hexdigest(),
                rows=(len(rows), len(rows)),
            )
        )
    # The untouched grain also needs native coverage across the expanded period.
    for index, download in enumerate(downloads):
        if download.kind in FINISHED and download.kind != grain:
            lines = bodies[download.name].decode().splitlines()
            if len(lines) > 1:
                fields = lines[1].split(",")
                lines.extend(
                    ",".join([str(year), *fields[1:]]) for year in (2089, 2090)
                )
            body = ("\n".join(lines) + "\n").encode()
            bodies[download.name] = body
            downloads[index] = replace(
                download,
                bytes=len(body),
                md5=hashlib.md5(body).hexdigest(),
                observed_sha256=hashlib.sha256(body).hexdigest(),
                rows=(len(lines) - 1, len(lines) - 1),
            )
    counts = {g: sum(d.rows[0] for d in downloads if d.kind == g) for g in FINISHED}
    cfg = replace(
        cfg,
        downloads=tuple(downloads),
        grain_rows={g: (n, n) for g, n in counts.items()},
        raw_rows=(sum(counts.values()), sum(counts.values())),
    )
    return write_files(tmp_path, bodies), cfg, tmp_path / "out"


@pytest.mark.parametrize("grain", FINISHED)
@pytest.mark.parametrize("case", ["two_files", "year_blocks", "isolated_year"])
def test_d1_coverage_duplicate_anywhere(tmp_path, monkeypatch, grain, case):
    monkeypatch.setattr(parser, "_BUCKET_RECORDS", 2, raising=False)
    rows = _rows(grain)
    rows[-1] = list(rows[0])
    if case == "isolated_year":
        rows[0][0] = rows[-1][0] = "2090"
        rows[1][0] = "2091"
        rows[-2][0] = "2089"
    groups = [rows[:4], rows[4:]] if case == "two_files" else [rows]
    with pytest.raises(AtlasError, match=r"^duplicate_trade_key$"):
        parser.parse_files(*_input(tmp_path, grain, groups))


@pytest.mark.parametrize("grain", FINISHED)
@pytest.mark.parametrize(
    "case,reason",
    [
        ("a", "duplicate_trade_key"),
        ("b", "year"),
        ("c", "duplicate_trade_key"),
        ("d", "duplicate_trade_key"),
    ],
)
def test_d2_coverage_refusal_order(tmp_path, monkeypatch, grain, case, reason):
    monkeypatch.setattr(parser, "_BUCKET_RECORDS", 2, raising=False)
    rows = _rows(grain)
    rows[4 if case != "b" else 8] = list(rows[0])
    if case in {"a", "b"}:
        rows[8 if case == "a" else 2][0] = "bad-year"
    paths, cfg, output = _input(tmp_path, grain, [rows])
    if case in {"c", "d"}:
        cfg = replace(
            cfg,
            downloads=tuple(
                replace(d, rows=(13, 13) if case == "c" else (0, 6))
                if d.kind == grain
                else d
                for d in cfg.downloads
            ),
        )
    with pytest.raises(AtlasError, match="^" + reason + "$"):
        parser.parse_files(paths, cfg, output)


def _snapshot(report, output):
    return {
        "report": report,
        "files": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(output.iterdir())
        },
    }


@pytest.mark.parametrize("grain", FINISHED)
def test_d3_coverage_distinct_components(tmp_path, monkeypatch, grain):
    monkeypatch.setattr(parser, "_BUCKET_RECORDS", 2, raising=False)
    countries = ["00Q"] if grain == FINISHED[0] else ["00Q", "00A"]
    first = ["2091", *countries, "000001", "invented-HS-A", "0"]
    rows = [first]
    for index in range(len(first) - 2):
        row = list(first)
        row[index] = (
            "2090" if index == 0 else "000002" if index == len(first) - 3 else "00B"
        )
        rows.append(row)
    rows.append(["2089", *countries, "000001", "invented-HS-A", "0"])
    paths, cfg, output = _input(tmp_path, grain, [rows])
    report = parser.parse_files(paths, cfg, output)
    assert _snapshot(report, output) == BASE_SNAPSHOTS["distinct-" + grain]


PARITY_MODES = (
    "plain",
    "mixed",
    "leaf",
    "narrower",
    "excluded",
    "dictionary-low",
    "dictionary-high",
    "trade-low",
    "trade-high",
    "grain-low",
    "grain-high",
    "total-low",
    "total-high",
)


def _parity_input(mode):
    raw, bodies = (
        level_input()
        if mode == "mixed"
        else level_input([("000001", "6")])
        if mode == "leaf"
        else (configuration(), plain_bodies())
    )
    if mode in {"narrower", "excluded"}:
        raw["year_selection"] = "narrower"
    if mode == "excluded":
        for item in raw["downloads"]:
            if item["kind"] in FINISHED:
                body = bodies[item["name"]]
                lines = body.splitlines(keepends=True)
                if len(lines) > 1:
                    body += lines[1].replace(b"2091", b"2090")
                    bodies[item["name"]] = body
                    item["rows"] = [len(lines), len(lines)]
        raw["grain_rows"] = {
            g: [sum(d["rows"][0] for d in raw["downloads"] if d["kind"] == g)] * 2
            for g in FINISHED
        }
        total = sum(span[0] for span in raw["grain_rows"].values())
        raw["raw_rows"] = [total, total]
    if "-" in mode:
        kind, edge = mode.split("-")

        def span(n):
            return [n, n + 1] if edge == "low" else [max(0, n - 1), n]

        if kind in {"dictionary", "trade"}:
            for item in raw["downloads"]:
                if (item["kind"] not in FINISHED) == (kind == "dictionary"):
                    item["rows"] = span(item["rows"][0])
        elif kind == "grain":
            raw["grain_rows"] = {g: span(v[0]) for g, v in raw["grain_rows"].items()}
        else:
            raw["raw_rows"] = span(raw["raw_rows"][0])
    return Config.from_mapping(bind_bodies(raw, bodies)), bodies


@pytest.mark.parametrize("mode", PARITY_MODES)
def test_d4_coverage_base_output_control(tmp_path, mode):
    cfg, bodies = _parity_input(mode)
    output = tmp_path / "out"
    report = parser.parse_files(write_files(tmp_path, bodies), cfg, output)
    assert _snapshot(report, output) == BASE_SNAPSHOTS[mode]


@pytest.mark.parametrize(
    "case,reason",
    [("success", None), ("duplicate", "duplicate_trade_key"), ("other", "year")],
)
def test_d5_coverage_cleanup(tmp_path, case, reason):
    rows = _rows(FINISHED[0])
    if case == "duplicate":
        rows[-1] = list(rows[0])
    elif case == "other":
        rows[-1][0] = "bad-year"
    args = _input(tmp_path, FINISHED[0], [rows])
    if reason:
        with pytest.raises(AtlasError, match="^" + reason + "$"):
            parser.parse_files(*args)
    else:
        parser.parse_files(*args)
    expected = {
        "pub_atlas_cpy_country.jsonl",
        "pub_atlas_cpy_product.jsonl",
        "pub_atlas_country_product_year.jsonl",
    }
    if case == "success":
        expected |= {
            "pub_atlas_cppy_country.jsonl",
            "pub_atlas_cppy_product.jsonl",
            "pub_atlas_country_partner_product_year.jsonl",
        }
    assert {p.name for p in args[2].iterdir()} == expected


def _memory_input(directory, count):
    raw, bodies = configuration(), plain_bodies()
    raw["country_width"] = 6
    bodies["invented-country.csv"] = (
        "code,name\nSYNTHQ,Invented target\n"
        + "".join(f"X{i:05d},Invented country\n" for i in range(2500))
    ).encode()
    raw["qatar_key"] = "SYNTHQ"
    raw["downloads"][-2]["rows"] = [2501, 2501]
    bodies["invented-cpy.csv"] = (
        bodies["invented-cpy.csv"].replace(b"00Q", b"SYNTHQ").replace(b"00A", b"X00000")
    )
    header = bodies["invented-cpp-0.csv"].splitlines(keepends=True)[0]
    for index in range(4):
        bodies[f"invented-cpp-{index}.csv"] = header
    paths = write_files(directory, bodies)
    name = "invented-cpp-0.csv"
    sha, md5 = hashlib.sha256(), hashlib.md5()
    size = 0
    with paths[name].open("wb") as target:
        target.write(header)
        sha.update(header)
        md5.update(header)
        size += len(header)
        for index in range(count):
            row = f"2091,X{index // 2500:05d},X{index % 2500:05d},000001,invented-HS-A,0\n".encode()
            target.write(row)
            sha.update(row)
            md5.update(row)
            size += len(row)
    bind_bodies(raw, bodies)
    for group in (raw["downloads"], raw["first_read_files"]):
        for item in group:
            if item["name"] == name:
                item.update(
                    bytes=size, md5=md5.hexdigest(), observed_sha256=sha.hexdigest()
                )
    for item in raw["downloads"]:
        if item["kind"] == FINISHED[1]:
            n = count if item["name"] == name else 0
            item["rows"] = [n, n]
    raw["grain_rows"][FINISHED[1]] = [count, count]
    raw["raw_rows"] = [count + 2, count + 2]
    (directory / "config.json").write_text(json.dumps(raw))


def _memory_child(directory):
    cfg = Config.from_mapping(json.loads((directory / "config.json").read_text()))
    parser.parse_files(
        {d.name: directory / d.name for d in cfg.downloads}, cfg, directory / "out"
    )
    print(
        json.dumps({"peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}),
        flush=True,
    )


def test_d6_behaviour_memory_bounded(tmp_path):
    started = time.monotonic()
    peaks = []
    for count in (1_000_000, 5_000_000):
        directory = tmp_path / str(count)
        _memory_input(directory, count)
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "from pathlib import Path; from custodian.tests.test_atlas_trade_key_bounded import _memory_child; import sys; _memory_child(Path(sys.argv[1]))",
                str(directory),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        peaks.append(json.loads(result.stdout)["peak_kib"])
    print(
        json.dumps(
            {
                "d6_rows": [1_000_000, 5_000_000],
                "peak_kib": peaks,
                "seconds": time.monotonic() - started,
            }
        ),
        flush=True,
    )
    assert peaks[1] <= peaks[0] + 64 * 1024, (
        peaks,
        "duplicate-key memory grew beyond 64 MiB",
    )


@settings(deadline=None)
@given(
    st.lists(
        st.tuples(
            st.integers(2089, 2091),
            st.sampled_from(["00A", "00B", "00Q"]),
            st.integers(1, 12),
        ),
        min_size=1,
        max_size=25,
    )
)
def test_generated_coverage_key_equality(keys):
    # Python tuple equality is the independent oracle, including repeated years.
    rows = [
        [str(year), country, f"{product:06d}", "invented-HS-A", "0"]
        for year, country, product in keys
    ]
    rows.extend(
        [
            [str(year), "00Q", "000012", "invented-HS-A", "0"]
            for year in (2089, 2090, 2091)
        ]
    )
    duplicate = len({tuple(row[:-2]) for row in rows}) != len(rows)
    with TemporaryDirectory() as directory:
        args = _input(Path(directory), FINISHED[0], [rows])
        if duplicate:
            with pytest.raises(AtlasError, match=r"^duplicate_trade_key$"):
                parser.parse_files(*args)
        else:
            assert parser.parse_files(*args)["by_grain"][FINISHED[0]]["raw"] == len(
                rows
            )
